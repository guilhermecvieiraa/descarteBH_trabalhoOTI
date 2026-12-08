"""Verifica consistência da versão publicada sem depender de contagens fixas."""
import csv
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import materiais_com_regras


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validar(root=ROOT):
    root = Path(root)
    data = root / "dist/dados"
    load = lambda name: json.loads((data / name).read_text(encoding="utf-8"))
    geo, meta, report = (load(n) for n in ("pontos.geojson", "metadados.json", "relatorio_qualidade.json"))
    manifest = json.loads((root / "fontes.json").read_text(encoding="utf-8"))
    rules = json.loads((root / "regras_materiais.json").read_text(encoding="utf-8"))
    features = geo["features"]
    require(geo["type"] == "FeatureCollection" and bool(features), "GeoJSON vazio/inválido")
    require(len(features) == meta["quantidade_total"] == report["quantidade_total"], "Totais divergentes")
    require(not report["rejeicoes"] and not report["registros_rejeitados"], "Lote com rejeições")
    require(meta["fontes"] == report["fontes"], "Metadados e relatório divergentes")
    ids = [f["properties"]["id"] for f in features]
    require(len(set(ids)) == len(ids), "Identificadores duplicados")
    sources = {s["slug"]: s for s in manifest["fontes"]}
    reports = {s["slug"]: s for s in report["fontes"]}
    require(len(sources) == len(manifest["fontes"]) and set(sources) == set(reports), "Fontes divergentes")
    require(set(sources) == {"ponto_verde", "urpv", "galpao"}, "Fonte obrigatória ausente")
    seen = Counter()
    origin_rows = set()
    mats = Counter()
    vocabulary = {m["id"]: m["quantidade"] for m in meta["materiais"]}
    for f in features:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"]
        require(f["geometry"]["type"] == "Point" and all(map(math.isfinite, (lon, lat))) and -44.2 <= lon <= -43.7 and -20.2 <= lat <= -19.6, "Coordenada inválida")
        require(p["nome"] and p["endereco"] and p["material_original"], "Campo essencial vazio")
        require(p["origens"] and p["tipo"] in sources, "Origem ou tipo inválido")
        keys = p["materiais_indexados"]
        require(set(keys) <= set(vocabulary) and len(keys) == len(set(keys)), "Material não reconhecido ou duplicado")
        expected, evidence = materiais_com_regras(p["material_original"], p["tipo"], rules)
        require(keys == expected and p["evidencias_materiais"] == evidence, "Índice ou evidências de materiais divergentes das regras")
        mats.update(keys)
        for origin in p["origens"]:
            src = reports[origin["fonte"]]
            require(origin["sha256"] == src["sha256"] and origin["data_referencia"] == src["data_referencia"], "Origem sem versão correspondente")
            require(2 <= origin["linha"] <= src["linhas_lidas"] + 1, "Linha de origem inválida")
            line_key = (origin["fonte"], origin["linha"])
            require(line_key not in origin_rows, "Linha de origem duplicada")
            origin_rows.add(line_key)
            seen[origin["fonte"]] += 1
    require(all(mats[k] == n for k, n in vocabulary.items()), "Contagem de materiais divergente")
    for slug, source in sources.items():
        r = reports[slug]
        path = root / "dados_brutos" / source.get("caminho", source["arquivo"])
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        require(digest == r["sha256"] and (not source.get("sha256") or digest == source["sha256"]), "Integridade do CSV bruto inválida")
        require(hashlib.sha256((data / r["arquivo_bruto_url"]).read_bytes()).hexdigest() == digest, "Cópia publicada do CSV inválida")
        require(seen[slug] == r["linhas_lidas"] > 0, "Quantidade de origens divergente")
        require(r["registros_aproveitados"] + r["duplicados_integrados"] == r["linhas_lidas"], "Contagem da fonte divergente")
        require(source["data_referencia"] == r["data_referencia"] and source["arquivo"] == r["arquivo"], "Manifesto diverge da publicação")
    with (data / "pontos.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    require([r["id"] for r in rows] == ids, "CSV tratado diverge do GeoJSON")
    for r, f in zip(rows, features):
        p = f["properties"]
        require(r["materiais_indexados"].split("|") == p["materiais_indexados"] if r["materiais_indexados"] else not p["materiais_indexados"], "Materiais divergentes entre CSV e GeoJSON")
        require([float(r["longitude"]), float(r["latitude"])] == f["geometry"]["coordinates"], "Coordenadas divergentes entre CSV e GeoJSON")
        require(all(str(p[k]) == r[k] for k in p if k not in ("origens", "materiais_indexados", "evidencias_materiais")), "Atributos divergentes entre CSV e GeoJSON")
        require(json.loads(r["origens"]) == p["origens"], "Origens divergentes entre CSV e GeoJSON")
        require(json.loads(r["evidencias_materiais"]) == p["evidencias_materiais"], "Evidências divergentes")
    print(f"Publicação válida: {len(features)} pontos, {len(sources)} fontes, {mats['colchao']} registros indexados para colchões.")
    return len(features)


if __name__ == "__main__":
    validar()

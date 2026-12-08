"""Sincronização CKAN em lote; a versão corrente só muda após validação."""
import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import processar
from scripts.validar_publicacao import validar

CKAN = "https://ckan.pbh.gov.br/pt_BR/api/3/action/package_show"
WFS = "https://bhmap.pbh.gov.br/v2/api/idebhgeo/wfs"
HOSTS = {"dados.pbh.gov.br", "ckan.pbh.gov.br", "bhmap.pbh.gov.br", "prefeitura.pbh.gov.br"}
LIMIT = 25 * 1024 * 1024


def verificar_url(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in HOSTS or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError(f"URL fora das origens oficiais permitidas: {url}")
    return url


class OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        verificar_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def baixar(url):
    request = urllib.request.Request(verificar_url(url), headers={"User-Agent": "DescarteBH/2.0 (projeto academico; consulta de dados abertos)"})
    opener = urllib.request.build_opener(OfficialRedirect())
    with opener.open(request, timeout=40) as response:
        verificar_url(response.geturl())
        content = response.read(LIMIT + 1)
        if len(content) > LIMIT or not content:
            raise ValueError("Resposta vazia ou maior que 25 MiB")
        if response.headers.get_content_type() == "text/html" or content.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            raise ValueError("Resposta HTML no lugar do dado esperado")
        return content


def consultar(source, fetch=baixar):
    slug = urllib.parse.urlsplit(source["url"]).path.rstrip("/").split("/")[-1]
    result = json.loads(fetch(CKAN + "?" + urllib.parse.urlencode({"id": slug})))
    if not result.get("success") or not isinstance(result.get("result"), dict):
        raise ValueError(f"{slug}: resposta CKAN inválida")
    package = result["result"]
    if package.get("name") != slug:
        raise ValueError(f"{slug}: conjunto divergente")
    return package


def selecionar(source, package):
    # Só arquivos versionados com o mesmo padrão nominal da fonte já validada.
    suffix = re.sub(r"^\d{8}_", "", source["arquivo"])
    pattern = re.compile(r"^(\d{8})_" + re.escape(suffix) + r"$", re.I)
    candidates = []
    for resource in package.get("resources", []):
        url = resource.get("url", "")
        filenames = [
            urllib.parse.unquote(urllib.parse.urlsplit(url).path.split("/")[-1]),
            resource.get("name") or "",
        ]
        for filename in filenames:
            if not filename.lower().endswith(".csv"):
                filename += ".csv"
            match = pattern.fullmatch(filename)
            if match and str(resource.get("format") or "CSV").strip().upper() == "CSV":
                try:
                    ref = datetime.strptime(match.group(1), "%Y%m%d").date()
                except ValueError:
                    continue
                if ref > datetime.now(timezone.utc).date():
                    continue
                candidates.append((ref, filename, resource))
                break
    if not candidates:
        raise ValueError(f"{source['slug']}: CSV versionado não encontrado; revisar catálogo")
    latest = max(item[0] for item in candidates)
    best = [item for item in candidates if item[0] == latest]
    if len(best) != 1:
        raise ValueError(f"{source['slug']}: múltiplos recursos na versão mais recente; revisar")
    ref, filename, resource = best[0]
    if ref < date.fromisoformat(source["data_referencia"]):
        raise ValueError(f"{source['slug']}: regressão de versão")
    verificar_url(resource["url"])
    if not resource.get("id"):
        raise ValueError("Recurso CKAN sem identificador")
    return ref.isoformat(), filename, resource


def sincronizar(root=ROOT, fetch=baixar, *, diagnostico=False):
    root = Path(root)
    manifest = json.loads((root / "fontes.json").read_text(encoding="utf-8"))
    previous = json.loads((root / "dist/dados/relatorio_qualidade.json").read_text(encoding="utf-8"))
    rules = json.loads((root / "regras_materiais.json").read_text(encoding="utf-8"))
    old_counts = {s["slug"]: s["linhas_lidas"] for s in previous["fontes"]}
    new_sources = []
    changed = False
    with tempfile.TemporaryDirectory(prefix="descarte-bh-") as tmp:
        stage = Path(tmp)
        shutil.copyfile(root / "regras_materiais.json", stage / "regras_materiais.json")
        raw = stage / "dados_brutos"
        shutil.copytree(root / "dados_brutos", raw)
        output = stage / "dist/dados"
        shutil.copytree(root / "dist/dados", output)
        for source in manifest["fontes"]:
            package = consultar(source, fetch)
            ref, filename, resource = selecionar(source, package)
            content = fetch(resource["url"])
            digest = hashlib.sha256(content).hexdigest()
            # Preserva tanto uma versão antiga quanto eventual correção no mesmo nome.
            rel = filename
            path = raw / filename
            if path.exists() and path.read_bytes() != content:
                rel = f"{digest}/{filename}"
                path = raw / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            previous_path = raw / source.get("caminho", source["arquivo"])
            previous_digest = hashlib.sha256(previous_path.read_bytes()).hexdigest()
            new = {**source, "arquivo": filename, "caminho": rel, "sha256": digest,
                   "data_referencia": ref, "recurso_url": resource["url"],
                   "recurso_id": resource["id"],
                   "licenca": package.get("license_title") or package.get("license_id") or source["licenca"],
                   "baixado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "nota": "CSV selecionado pelo catálogo CKAN; data de referência extraída do nome original."}
            # Não regenera a base a cada consulta sem alteração.
            if previous_digest == digest and all(new[k] == source.get(k) for k in ("arquivo", "caminho", "sha256", "recurso_url", "recurso_id", "licenca", "data_referencia")):
                new = source
            else:
                changed = True
            new_sources.append(new)
            print(f"{source['slug']}: {filename} | SHA-256 {digest[:12]}")
        candidate = {**manifest, "fontes": new_sources}
        (stage / "fontes.json").write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # Mesmo no diagnóstico, valida conteúdo de todas as fontes e variação.
        report = processar(raw, output, candidate, regras=rules, estrito=True, diretorio_historico=stage / "historico")
        for s in report["fontes"]:
            old = old_counts[s["slug"]]
            if old and abs(s["linhas_lidas"] - old) / old > .30:
                raise ValueError(f"{s['slug']}: variação >30% ({old} -> {s['linhas_lidas']}); revisão manual necessária")
        validar(stage)
        if diagnostico:
            print("CKAN: catálogo, download e lote candidatos validados; sem gravação.")
            return report
        if changed:
            # A publicação remota só acontece depois do commit de todo o lote.
            shutil.copytree(raw, root / "dados_brutos", dirs_exist_ok=True)
            shutil.copytree(output, root / "dist/dados", dirs_exist_ok=True)
            shutil.copytree(stage / "historico", root / "historico", dirs_exist_ok=True)
            shutil.copyfile(stage / "fontes.json", root / "fontes.json")
        else:
            validar(root)
        status = {"ultima_verificacao_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "resultado": "atualizado" if changed else "sem_alteracao",
                  "fontes": {s["slug"]: s["data_referencia"] for s in new_sources},
                  "hashes": {s["slug"]: s["sha256"] for s in report["fontes"]}}
        target = root / "dist/dados/status_atualizacao.json"
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(target)
        print("Sincronização concluída:", status["resultado"])
        return report


def diagnosticar_wfs(fetch=baixar, camada=None):
    # Descoberta somente, sem pressupor nomes de camadas ou CRS.
    xml = fetch(WFS + "?" + urllib.parse.urlencode({"service": "WFS", "request": "GetCapabilities", "version": "2.0.0"}))
    root = ET.fromstring(xml)
    names = [node.findtext("{*}Name") for node in root.findall(".//{*}FeatureType")]
    names = [name for name in names if name]
    if not names:
        raise ValueError("WFS sem camadas anunciadas ou resposta de exceção")
    relevant = [name for name in names if re.search(r"urp[v]?|recicla|ponto.?verde|\blev\b|galpao", name, re.I)]
    print(json.dumps({"total_camadas": len(names), "candidatas": relevant, "camadas": names}, ensure_ascii=False))
    if camada:
        if camada not in names:
            raise ValueError("Camada não anunciada pelo WFS")
        for request in ("DescribeFeatureType", "GetFeature"):
            params = {"service": "WFS", "version": "2.0.0", "request": request, "typeNames": camada}
            if request == "GetFeature":
                params["count"] = 1
            result = ET.fromstring(fetch(WFS + "?" + urllib.parse.urlencode(params)))
            expected = "schema" if request == "DescribeFeatureType" else "FeatureCollection"
            if result.tag.split("}")[-1] != expected:
                raise ValueError(f"WFS {request}: resposta não reconhecida")
            if request == "GetFeature" and not list(result.findall(".//{*}member")):
                raise ValueError("WFS: camada sem feição de amostra")
            print(f"WFS {request}: formato XML validado.")
    return names


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnostico", action="store_true", help="Consulta e valida CKAN sem alterar arquivos")
    parser.add_argument("--wfs", action="store_true", help="Descobre as camadas WFS sem alterar arquivos")
    parser.add_argument("--camada", help="Com --wfs, valida o esquema e uma feição da camada anunciada")
    args = parser.parse_args()
    try:
        if args.wfs:
            diagnosticar_wfs(camada=args.camada)
        else:
            sincronizar(diagnostico=args.diagnostico)
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
        print(f"Falha; interrompa a publicação: {error}", file=sys.stderr)
        sys.exit(1)

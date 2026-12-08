import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pipeline
from scripts.atualizar_fontes import CKAN, diagnosticar_wfs, selecionar, sincronizar, verificar_url
from scripts.validar_publicacao import validar

ROOT = Path(__file__).resolve().parents[1]


class AtualizacaoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copyfile(ROOT / "tests/fixtures/fontes.json", self.root / "fontes.json")
        shutil.copyfile(ROOT / "regras_materiais.json", self.root / "regras_materiais.json")
        self.manifest = json.loads((self.root / "fontes.json").read_text())
        self.rules = json.loads((self.root / "regras_materiais.json").read_text())
        raw = self.root / "dados_brutos"
        raw.mkdir()
        for source in self.manifest["fontes"]:
            shutil.copyfile(ROOT / "dados_brutos" / source["arquivo"], raw / source["arquivo"])
        pipeline.processar(raw, self.root / "dist/dados", self.manifest, regras=self.rules,
                           estrito=True, diretorio_historico=self.root / "historico")
        self.catalog = {}
        self.downloads = {}
        for src in self.manifest["fontes"]:
            dataset = src["url"].rsplit("/", 1)[-1]
            filename = src["arquivo"]
            url = "https://dados.pbh.gov.br/resource/" + filename
            self.catalog[dataset] = {"name": dataset, "resources": [
                {"id": src["slug"], "url": url, "name": filename, "format": "CSV"}]}
            self.downloads[url] = (self.root / "dados_brutos" / src.get("caminho", filename)).read_bytes()

    def fetch(self, url):
        if url.startswith(CKAN):
            key = parse_qs(urlsplit(url).query)["id"][0]
            return json.dumps({"success": True, "result": self.catalog[key]}).encode()
        return self.downloads[url]

    def snapshot(self):
        return {str(p.relative_to(self.root)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def test_regra_material_oficial_preserva_literal(self):
        material = "CARCAÇAS DE ELETRODOMÉSTICOS, MÓVEIS INSERVÍVEIS"
        self.assertNotIn("colchao", pipeline.materiais_literal(material))
        keys, evidence = pipeline.materiais_com_regras(material, "urpv", self.rules)
        self.assertIn("colchao", keys)
        self.assertIn("metal", keys)
        self.assertNotIn("carcacas_eletrodomesticos", keys)
        self.assertEqual(evidence["carcacas_eletrodomesticos"]["acao"], "suspenso")
        self.assertTrue(evidence["colchao"]["url"].startswith("https://prefeitura.pbh.gov.br/"))
        self.assertNotIn("colchao", pipeline.materiais_com_regras(material, "galpao", self.rules)[0])

    def test_diagnostico_nao_altera_arquivos(self):
        before = self.snapshot()
        sincronizar(self.root, self.fetch, diagnostico=True)
        self.assertEqual(before, self.snapshot())

    def test_atualizacao_e_idempotencia(self):
        report = sincronizar(self.root, self.fetch)
        self.assertEqual(report["quantidade_total"], 94)
        self.assertEqual(validar(self.root), 94)
        before = self.snapshot()
        report = sincronizar(self.root, self.fetch)
        after = self.snapshot()
        status = json.loads((self.root / "dist/dados/status_atualizacao.json").read_text())
        self.assertEqual(status["resultado"], "sem_alteracao")
        self.assertEqual({k:v for k,v in before.items() if not k.endswith("status_atualizacao.json")},
                         {k:v for k,v in after.items() if not k.endswith("status_atualizacao.json")})

    def test_versao_mais_recente_e_preservacao_do_original(self):
        src = self.manifest["fontes"][0]
        dataset = src["url"].rsplit("/",1)[-1]
        old = self.catalog[dataset]["resources"][0]
        new_name = "20261201_" + src["arquivo"].split("_", 1)[1]
        url = "https://dados.pbh.gov.br/resource/" + new_name
        self.catalog[dataset]["resources"].append({"id":"new", "url":url, "format":"CSV", "name":new_name})
        self.downloads[url] = self.downloads[old["url"]]
        sincronizar(self.root, self.fetch)
        result = json.loads((self.root / "fontes.json").read_text())
        self.assertEqual(result["fontes"][0]["data_referencia"], "2026-12-01")
        self.assertTrue((self.root / "dados_brutos" / src["arquivo"]).exists())

    def test_csv_com_mesmo_nome_corrigido_preservado(self):
        src = self.manifest["fontes"][0]
        path = self.root / "dados_brutos" / src["arquivo"]
        original = path.read_bytes()
        url = self.catalog[src["url"].rsplit("/",1)[-1]]["resources"][0]["url"]
        self.downloads[url] = original + b"\n"
        sincronizar(self.root, self.fetch)
        result = json.loads((self.root / "fontes.json").read_text())["fontes"][0]
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual((self.root / "dados_brutos" / result["caminho"]).read_bytes(), original + b"\n")

    def test_falha_http_e_html_nao_troca_base(self):
        before = self.snapshot()
        real = self.fetch
        def fail(url):
            if url.startswith(CKAN):
                return real(url)
            raise HTTPError(url, 403, "Forbidden", {}, None)
        with self.assertRaises(HTTPError):
            sincronizar(self.root, fail)
        self.assertEqual(before, self.snapshot())
        self.downloads[next(iter(self.downloads))] = b"<html>Servico indisponivel</html>"
        with self.assertRaises(ValueError):
            sincronizar(self.root, self.fetch)
        self.assertEqual(before, self.snapshot())

    def test_reducao_brusca_e_linha_invalida_nao_trocam_base(self):
        before = self.snapshot()
        url = next(iter(self.downloads))
        original = self.downloads[url]
        self.downloads[url] = b"\n".join(original.splitlines()[:2]) + b"\n"
        with self.assertRaises(ValueError):
            sincronizar(self.root, self.fetch)
        self.assertEqual(before, self.snapshot())
        self.downloads[url] = original + b"linha;invalida\n"
        with self.assertRaises(ValueError):
            sincronizar(self.root, self.fetch)
        self.assertEqual(before, self.snapshot())

    def test_regressao_ambiguidade_e_url_nao_oficial(self):
        src = self.manifest["fontes"][0]
        pkg = self.catalog[src["url"].rsplit("/",1)[-1]]
        old = pkg["resources"][0]
        pkg["resources"] = [dict(old, url=old["url"].replace("20261103","20261001"), name=old["name"].replace("20261103","20261001"))]
        with self.assertRaises(ValueError):
            selecionar(src, pkg)
        pkg["resources"] = [old, dict(old, id="ambiguous")]
        with self.assertRaises(ValueError):
            selecionar(src, pkg)
        with self.assertRaises(ValueError):
            verificar_url("https://dados.pbh.gov.br.example.org/a.csv")

    def test_wfs_descoberta(self):
        sample = b'<WFS_Capabilities xmlns="http://www.opengis.net/wfs/2.0"><FeatureTypeList><FeatureType><Name>teste:URPV</Name></FeatureType></FeatureTypeList></WFS_Capabilities>'
        self.assertEqual(diagnosticar_wfs(lambda _:sample), ["teste:URPV"])
        with self.assertRaises(ValueError):
            diagnosticar_wfs(lambda _:b"<ExceptionReport/>")

    def test_wfs_amostra_de_camada_anunciada(self):
        caps = b'<WFS_Capabilities><FeatureTypeList><FeatureType><Name>teste:URPV</Name></FeatureType></FeatureTypeList></WFS_Capabilities>'
        def fetch(url):
            request = parse_qs(urlsplit(url).query)["request"][0]
            return {"GetCapabilities": caps, "DescribeFeatureType": b"<schema/>",
                    "GetFeature": b"<FeatureCollection><member><URPV/></member></FeatureCollection>"}[request]
        self.assertEqual(diagnosticar_wfs(fetch, camada="teste:URPV"), ["teste:URPV"])
        with self.assertRaises(ValueError):
            diagnosticar_wfs(fetch, camada="teste:desconhecida")

    def test_validador_detecta_hash_e_contagem(self):
        p = self.root / "dist/dados/metadados.json"
        orig = p.read_bytes()
        payload = json.loads(orig)
        payload["materiais"][0]["quantidade"] += 1
        p.write_text(json.dumps(payload))
        with self.assertRaises(ValueError):
            validar(self.root)
        p.write_bytes(orig)
        src = self.manifest["fontes"][0]
        p = self.root / "dados_brutos" / src["arquivo"]
        p.write_bytes(p.read_bytes() + b"corrompido")
        with self.assertRaises(ValueError):
            validar(self.root)


if __name__ == "__main__":
    unittest.main()

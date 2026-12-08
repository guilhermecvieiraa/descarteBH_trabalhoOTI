# Descarte BH

Plataforma acadêmica funcional conforme o diagnóstico e a entrega técnica: dados reais da PBH, mapa Leaflet/OpenStreetMap, recuperação por material e localização, metadados e auditoria.

O Descarte BH é um site estático hospedado no GitHub Pages. A raiz do repositório contém `.github`, `dist`, `dados_brutos`, `fontes.json`, `pipeline.py`, testes e documentação técnica.

- Site publicado: https://guilhermecvieiraa.github.io/descarteBH_trabalhoOTI/
- Repositório: https://github.com/guilhermecvieiraa/descarteBH_trabalhoOTI

## Abrir

No terminal desta pasta:

```powershell
python -m http.server 4173 --bind 127.0.0.1 --directory dist
```

Acesse http://127.0.0.1:4173 . Não abra index.html diretamente por duplo clique: a interface usa fetch para carregar a base.

## Conexão dos dados

`dados_brutos/*.csv → pipeline.py → dist/dados/pontos.geojson → dist/app.js → mapa e lista`

O navegador carrega GeoJSON, metadados e relatório por HTTP. Todos os filtros são aplicados à mesma coleção para sincronizar mapa, contagem e lista. Não há banco SQL necessário nesta entrega. Os dados representam uma versão de referência, não consulta em tempo real à PBH.

Os arquivos da versão inicial são `dados_brutos/20261103_ponto_verde.csv`, `dados_brutos/20261103_unidade_recebimento_pequenos_volumes.csv` e `dados_brutos/20261103_galpao_reciclagem.csv`. O manifesto `fontes.json` indica as entradas efetivas de cada versão. A origem declarada do arquivo fica separada do tipo identificado no registro. O importador preserva a origem declarada. A execução automática em modo estrito interrompe a publicação se o tipo do registro divergir da fonte esperada. Duplicados exatos são integrados, preservando ambas as origens. O relatório de qualidade distingue coordenadas coincidentes de endereços compartilhados, preservando os registros para revisão.

## Enviar alterações ao GitHub

O projeto já possui repositório remoto configurado e publicação pelo GitHub Pages.

Para enviar alterações a partir de um clone local com permissão de escrita:

```bash
git status
git add .
git commit -m "Atualiza plataforma Descarte BH"
git pull --rebase origin main
git push origin main
```

Se o Git identificar conflitos durante o rebase, eles devem ser resolvidos e os testes executados novamente antes do push.

Não envie ambientes virtuais, `node_modules`, caches ou resultados temporários de testes. Esses arquivos estão configurados no `.gitignore`.

A pasta `dist` contém o site publicado e deve ser versionada.

## Publicar no GitHub Pages

O workflow `.github/workflows/pages.yml` publica somente a pasta `dist`, usando GitHub Actions. Em pushes, o workflow valida a base já versionada; no agendamento diário ou no modo sincronizar, consulta os três conjuntos por CKAN, valida o lote, versiona a atualização e só então publica. Falhas mantêm a versão anterior do site.

1. Após enviar os arquivos, abra o repositório no GitHub.
2. Em **Settings → Pages → Build and deployment**, selecione **GitHub Actions** como Source.
3. Em **Actions**, abra **Validar, sincronizar e publicar Descarte BH** e execute **Run workflow** na branch `main`, escolhendo o modo `publicar`. Essa execução manual também permite publicar caso o primeiro push tenha ocorrido antes da ativação de Pages.
4. Quando a execução terminar, o link estará no ambiente `github-pages` e na página de configuração de Pages. Normalmente o endereço de um repositório de projeto tem o formato `https://SEU_USUARIO.github.io/descarte-bh/`.

Novos pushes na branch `main` que alterem `dist` ou o workflow iniciam a publicação. GitHub Pages precisa estar disponível para a visibilidade e o plano do repositório. O workflow usa o token automático do GitHub Actions: não adicione tokens pessoais aos arquivos.

Os caminhos do aplicativo são relativos, permitindo que logo, estilos, scripts e GeoJSON carreguem também sob `/nome-do-repositorio/`.

Documentação oficial: https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages

## Atualizar a base

Sincronização prevista diariamente às 08h17 (Brasília), sujeita à fila do GitHub Actions e à disponibilidade da PBH. O catálogo é consultado via CKAN; nenhuma atualização é prometida em tempo real. A conexão real foi verificada em 08/12/2026. Antes de publicar no GitHub, repita o diagnóstico no ambiente de execução:

```bash
python -m pip install -r requirements.txt
python scripts/atualizar_fontes.py --diagnostico
python scripts/atualizar_fontes.py --wfs
python scripts/validar_publicacao.py
```

O diagnóstico CKAN não grava dados. O diagnóstico WFS descobre camadas; com `--wfs --camada NOME_ANUNCIADO` verifica também o esquema e uma amostra. Camadas verificadas com amostra: `ide_bhgeo:PONTO_VERDE`, `ide_bhgeo:URPV` e `ide_bhgeo:GALPAO_RECICLAGEM`. WFS não é usado para substituir CSVs sem validação do mapeamento integral. Para sincronizar manualmente por CKAN, execute `python scripts/atualizar_fontes.py` ou escolha `sincronizar` no workflow. O token do workflow precisa poder gravar na branch main; não desative proteções da branch sem acordo do grupo. Se a gravação não for permitida, atualize por branch e PR.

Caso seja necessário atualizar a partir de CSVs baixados manualmente:

1. Baixe a versão CSV desejada em cada portal oficial e preserve o nome original em `dados_brutos`.
2. Atualize `fontes.json` com nome do arquivo, conjunto, data de referência, URL específica do recurso e data real do download, quando conhecidas. Não use data de modificação da página como data do conteúdo.
3. Instale as dependências, se necessário: `python -m pip install -r requirements.txt`.
4. Execute `python pipeline.py`.
5. Confira `dist/dados/relatorio_qualidade.json` e uma amostra dos pontos.
6. Envie ao GitHub as mudanças dos CSVs, manifesto, histórico e arquivos gerados em `dist/dados`. O workflow publicará a nova versão de `dist`.

O pipeline preserva CSV bruto por SHA-256 em `dist/dados/brutos` e snapshots de metadados/relatório em `historico`. Não concatena automaticamente arquivos antigos: somente fontes explicitamente configuradas entram no mapa. O processamento estrito rejeita fontes vazias, registros inválidos, mudanças de tipo ou descrições de material com restrições que exigem revisão. A sincronização também interrompe lotes com regressão de versão ou variação superior a 30% em qualquer fonte; mudanças legítimas devem ser revisadas e incorporadas manualmente. Campos de proveniência desconhecidos são nulos. Os hashes permitem verificar integridade, não autenticidade da publicação.

Galpão Reciclagem entra na plataforma por uma fonte e um mapeamento explícitos em `fontes.json`. A associação/cooperativa é preservada nos dados e nos detalhes do ponto quando o CSV a informa; campos ausentes, como e-mail, regional e referência nessa versão do arquivo, permanecem não informados.

## Localização e serviços

Digite bairro, regional ou termos do endereço para filtrar os campos locais. Para distância, use GPS (com permissão), marque no mapa ou clique em Localizar endereço. Nesse último caso, o texto é enviado ao Photon/Komoot somente após ação explícita, sem autocomplete remoto, com cache em memória e timeout. Resultados ficam limitados ao entorno de BH; o usuário escolhe uma sugestão. Falhas mantêm o filtro textual. URL do serviço e tiles podem ser alterados em `dist/config.json`. O serviço público Photon é apropriado para uso moderado de protótipo e não garante disponibilidade. Em escala, configure instância/provedor próprio. Coordenadas GPS não são persistidas. Distâncias usam Haversine (linha reta), não rotas. A rota é aberta externamente no Google Maps. Quando não existem pontos dentro do raio escolhido, a interface apresenta até cinco pontos mais próximos fora desse raio, respeitando os demais filtros. Essa situação é informada ao usuário. Um endereço pesquisado não precisa corresponder ao endereço de um ponto de descarte.

Os tiles OpenStreetMap, geocodificador e fontes tipográficas precisam de internet. Leaflet está incluído localmente; mesmo se o fundo do mapa falhar, lista e filtros permanecem disponíveis. Créditos OSM são visíveis no mapa. Leaflet: licença BSD-2-Clause em `dist/vendor/LEAFLET-LICENSE`.

## Identificação visual dos equipamentos

As janelas de detalhes apresentam fotografias de referência de Ponto Verde, URPV e Galpão de Reciclagem.

As imagens são ilustrativas e não devem ser interpretadas como fotografias do endereço selecionado. A foto do galpão, em `dist/imagens/galpao-asmare-equipe.jpeg`, mostra a fachada da Asmare e foi enviada pela equipe do projeto. Ela não representa necessariamente as demais unidades nem a aparência atual do local. O crédito aparece na interface.

O logotipo utiliza imagem com fundo transparente, integrada à identidade visual da plataforma.

As fotos de Ponto Verde e URPV dependem de URLs externas. A foto do galpão é um arquivo local enviado pela equipe do projeto.

## Verificação

```powershell
python -m unittest discover -s tests -p "test_*.py"
npm test
npm run test:browser
```

Para preparar os testes de navegador em outro computador: `npm install` e `npx playwright install chromium`. Node não é necessário para servir ou utilizar o site; apenas para manutenção das dependências e testes.

Consulte DOCUMENTACAO.md para requisitos, esquema de metadados e modelo ER. A implementação não representa o relatório acadêmico integral da Etapa 2.

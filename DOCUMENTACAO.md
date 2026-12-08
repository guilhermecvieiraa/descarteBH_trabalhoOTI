# Correspondência com os documentos

## Requisitos implementados

| Requisito | Implementação e verificação |
|---|---|
| Dados reais e conexão com a interface | Pipeline gera GeoJSON consumido por fetch em app.js; mesma coleção alimenta mapa/lista |
| Aquisição e proveniência | Manifesto fontes.json, nomes originais, referência temporal, URLs e SHA-256; desconhecidos nulos |
| Validação | Colunas, identificadores, quantidade de campos, POINT e limites do entorno de BH |
| Classificação | Texto original preservado; correspondência literal e regras oficiais rastreáveis em regras_materiais.json |
| Busca avançada | Material múltiplo (qualquer/todos), texto de localização sem acentos, regional e tipo em interseção |
| Localização | Endereço geocodificado selecionado pelo usuário, GPS ou marcação no mapa; raio, ordenação por distância e sugestão dos cinco pontos mais próximos quando não há resultados dentro do raio || Georreferenciamento | pyproj EPSG:31983 → EPSG:4326; ordem GeoJSON longitude, latitude |
| Metadados descritivos | Identificador, nome, associação/cooperativa quando disponível, endereço, referência, bairro, regional, horário e material original |
| Metadados temáticos | Vocabulário de materiais, rótulos e critério de indexação |
| Metadados administrativos | Fonte, arquivo, linha, hash, datas, codificação, separador e colunas |
| Metadados técnicos | Formato, idioma, cobertura, CRS e ordem das coordenadas |
| Auditoria | Relatório por fonte e linha rejeitada, duplicados integrados, coordenadas coincidentes e endereços compartilhados |
| Transparência | Modal de fontes, dicionário, limitações e download de CSV bruto/tratado, GeoJSON e JSON |
| Acessibilidade e celular | HTML semântico, labels, teclado, foco visível, dialogs nativos, lista alternativa ao mapa, layouts responsivos |
| Referências visuais | Logotipo com fundo transparente e fotografias de Ponto Verde, URPV e Galpão, com descrição alternativa e crédito; a foto do galpão é local e enviada pela equipe |

## Organização e gestão dos registros

Metadados inspirados nos elementos Dublin Core (título, criador, publicador, idioma, cobertura, formato, fonte, identificador e datas), sem declarar certificação ou conformidade integral com um padrão. Os campos efetivos são documentados em dist/dados/metadados.json e expostos na interface.

A fonte é o conjunto de publicação; o tipo é uma característica do registro. Esses conceitos não são intercambiáveis. Cada identificação é prefixada por fonte e esquema para evitar colisões entre tipos. A integração de duplicados só ocorre quando atributos semânticos e coordenadas coincidem; todas as origens são preservadas. Registros com coordenadas coincidentes são sinalizados separadamente daqueles que compartilham endereço. Nenhum registro é eliminado apenas por proximidade ou coincidência de endereço.

Preservação: CSVs de aquisição permanecem intactos; cópias de integridade são endereçadas por hash e snapshots de processamento ficam em historico. A visualização corrente usa somente as versões selecionadas no manifesto. A versão de referência é extraída do nome do download quando indicada; horário de download não foi inferido da data do sistema de arquivos. A retenção e destinação formal dos registros, responsáveis por revisão e relatório acadêmico completo ainda devem ser definidos pelo grupo; não foi inventada uma tabela institucional de temporalidade.

## Modelo ER lógico

```mermaid
erDiagram
  FONTE ||--o{ VERSAO_ARQUIVO : publica
  VERSAO_ARQUIVO ||--o{ ORIGEM_REGISTRO : contem
  PONTO ||--|{ ORIGEM_REGISTRO : possui
  PONTO }o--o{ MATERIAL : menciona
  PROCESSAMENTO ||--o{ VERSAO_ARQUIVO : utiliza
  PROCESSAMENTO ||--o{ REJEICAO : documenta
  FONTE { string slug PK string nome string url }
  VERSAO_ARQUIVO { string sha256 PK string arquivo date referencia string recurso_url datetime baixado_em }
  PONTO { string id PK string tipo string nome string associacao_cooperativa string endereco string bairro string regional float longitude float latitude string horario_original string material_original }
  ORIGEM_REGISTRO { string ponto_id FK string sha256 FK string id_registro int linha }
  MATERIAL { string id PK string rotulo }
  PROCESSAMENTO { datetime processado_em PK int quantidade_total }
  REJEICAO { string arquivo int linha string motivo }
```

O modelo é lógico. A implementação desta entrega usa documentos GeoJSON/JSON e não exige SQL.

O manifesto configura Ponto Verde, URPV e Galpão de Reciclagem. O CSV de Galpão usa um mapeamento explícito entre os cabeçalhos `ID_GALPAO_RECICLAGEM`, `NOME_GALPAO_RECICLAGEM`, `TIPO_RESIDUOS`, `NOME_BAIRRO_POPULAR` e os demais campos presentes no arquivo. A associação/cooperativa é preservada em `associacao_cooperativa`. O dicionário consultado menciona um campo de e-mail, mas ele não existe no CSV recebido e não é preenchido.

## Busca complementar por proximidade

A plataforma permite que o usuário selecione um endereço geocodificado, utilize GPS ou marque uma posição no mapa.

Inicialmente, a recuperação considera os pontos que atendem aos filtros selecionados e estão dentro do raio informado.

Quando não há resultados dentro desse raio, a função nearestPoints consulta os registros que atendem aos demais filtros, desconsidera temporariamente a restrição de distância e retorna até cinco pontos ordenados pela proximidade.

O cálculo utiliza a fórmula de Haversine. As distâncias representam aproximações em linha reta, não trajetos pelas vias públicas.

A busca complementar não altera os dados originais nem atribui materiais aos equipamentos. Os filtros de material, regional e tipo continuam sendo respeitados.

## Fotografias de referência

A interface apresenta fotografias ilustrativas para Ponto Verde, URPV e Galpão de Reciclagem. A foto do galpão é uma fotografia da fachada da Asmare enviada pela equipe do projeto e armazenada em `dist/imagens/galpao-asmare-equipe.jpeg`. Ela serve como referência visual, mas não representa cada galpão listado nem necessariamente a aparência atual desta unidade.

As imagens são utilizadas para auxiliar o reconhecimento visual dos equipamentos. Não representam necessariamente a unidade específica selecionada pelo usuário.

As fotos de Ponto Verde e URPV são carregadas de publicações da Prefeitura de Belo Horizonte. A foto do galpão é servida localmente a partir do repositório e tem crédito para a equipe do projeto. A interface informa seu caráter de referência visual.

As fotos de Ponto Verde e URPV dependem de recursos externos e podem ficar indisponíveis. O aplicativo trata falhas de carregamento sem impedir a consulta dos dados do ponto. A foto do galpão está armazenada no repositório.

A disponibilidade pública das fotografias não representa, por si só, autorização irrestrita de reprodução. Suas condições de reutilização precisam ser verificadas.

## Limitações de interpretação

Colchões e metais são acrescentados às URPVs por orientação geral oficial da SLU, não por associação automática com móveis. A menção a carcaças de eletrodomésticos permanece no CSV original, mas a busca é suspensa para esse material nas URPVs até esclarecimento da SLU. As regras e sua proveniência são registradas em evidencias_materiais; nenhuma aceitação individual é garantida. O texto de horários não gera selo de “aberto agora”. Busca sem resultado não comprova inexistência de serviço nem proibição. Dados e regras de aceitação precisam de conferência com a PBH.

## Fontes técnicas

- https://prefeitura.pbh.gov.br/slu/informacoes/servicos/urpvs-enderecos
- https://prefeitura.pbh.gov.br/bhgeo/acesso-aos-dados
- https://dados.pbh.gov.br/

- https://dados.pbh.gov.br/dataset/ponto-verde
- https://dados.pbh.gov.br/dataset/unidadade-de-recebimento-de-pequenos-volumes-urpv
- https://dados.pbh.gov.br/dataset/galpao-reciclagem
- https://leafletjs.com/reference-1.9.4.html
- https://github.com/komoot/photon
- https://operations.osmfoundation.org/policies/tiles/

## Referências das fotografias

- Ponto Verde: https://prefeitura.pbh.gov.br/noticias/prefeitura-implanta-novos-equipamentos-e-moderniza-coleta-seletiva-na-cidade
- URPV: https://prefeitura.pbh.gov.br/noticias/requalificacao-de-fachadas-de-urpvs-inibe-mau-uso-dos-equipamentos
- Galpão de Reciclagem — fachada da Asmare (foto enviada pela equipe do projeto): `dist/imagens/galpao-asmare-equipe.jpeg`

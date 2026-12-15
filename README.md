[🚀 Abrir o RefCycle online](https://refcycle.streamlit.app)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25245300.svg)](https://doi.org/10.5281/zenodo.25245300)

# RefCycle — simulação e comparação de refrigerantes

Aplicativo Streamlit e modelo Python para ciclos simples de compressão de vapor. O projeto compara sete refrigerantes, calcula COP, consumo, capacidade volumétrica e TEWI, e inclui análise de sensibilidade Sobol e robustez do ranking.

**Versão do modelo:** `1.0.0`. Resultados são comparativos e exploratórios; consulte as hipóteses, dados e limitações antes de usá-los como evidência de desempenho de um equipamento real.

## Licença

O código deste projeto está disponível sob a licença [MIT](LICENSE).

O histórico da primeira versão pública está em [CHANGELOG.md](CHANGELOG.md).

## Executar localmente

```bash
pip install -r requirements.txt
streamlit run app.py
```

Para instalar também as ferramentas de desenvolvimento e executar as verificações automatizadas disponíveis:

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Uso em Python

```python
import refcycle as rc
import validation as val

resultados = rc.run_grid(rc.FLUIDS, [35, 40, 45, 50, 55])
caso = rc.simulate("R134a", 45, rc.Params(eta_is=0.65))
domanski = val.reproduce_domanski("electrical")
makhnatch = val.compare_points(val.MAKHNATCH_2017)
cabello = val.compare_points(val.CABELLO_2015)
```

## Modelo e interface

- Parâmetros do ciclo e do ambiente ficam em `Params` e `EnvParams`.
- O R744 usa otimização da pressão alta.
- O modelo permite perdas de pressão fixas e perdas expressas como variação de temperatura de saturação (`loss_model="dtsat"`).
- Na barra lateral, o app escolhe entre a queda fixa em kPa do modelo do TCC e a convenção de 1 K de ΔTsat usada na comparação com Domanski. A seleção altera o cenário principal.
- Na aba **Sensibilidade do ranking**, os dois cenários de perda são comparados separadamente enquanto só `eta_is` varia. O valor de referência do caso-base é 0.65, confirmado como ponto nominal na reprodução de Domanski et al. (2005). O intervalo padrão 0.60–0.80 é exploratório: não há uma faixa experimental validada para o compressor específico do TCC.
- O app mostra COP médio, mínimo e máximo observados nas amostras, percentis, frequência de primeiro lugar e comparações par a par condicionais à faixa amostrada. Mínimo e máximo dependem dos valores amostrados; não são limites físicos garantidos. As frequências não são probabilidades calibradas da realidade.
- A aba de sensibilidade oferece um CSV com os resultados e configurações usados, além de outro CSV com as comparações par a par em formato de tabela.
- Ciclo e custo e TEWI oferecem CSV e PDF. As análises de ranking e Sobol também exportam CSV/PDF; os arquivos registram a versão e as configurações relevantes.
- Na barra lateral, a tarifa elétrica já pode ser ajustada. As horas anuais agora são calculadas por `horas por dia × dias por ano`; os valores padrão (4 h/dia e 250 dias/ano) mantêm o cenário anterior de 1.000 h/ano.
- O TEWI permite uma carga igual para todos ou uma carga específica por refrigerante. No modo específico, cada valor começa em 1 kg apenas para preservar a referência anterior; substitua pelos valores da instalação ou por fontes técnicas antes de interpretar as emissões diretas.
- O GWP100 do TEWI pode usar AR4 ou AR6; AR4 é o padrão histórico. Valores usados em AR4: R22 1810, R134a 1430, R410A 2088, R32 675, R290 3.3, R1234yf 4 e R744 1. O AR4 do IPCC não lista diretamente o GWP do R1234yf; o valor 4 é um valor legado apresentado pelo [ASHRAE Handbook, capítulo 1](https://handbook.ashrae.org/handbooks/R26/IP/r26_ch01/R26_ch01_ip.aspx). Valores AR6: R22 1960, R134a 1530, R410A 2256, R32 771, R1234yf 0.501 e R744 1, conforme a mesma tabela ASHRAE. Para R290, 0.02 segue o cálculo do Anexo VI do [Regulamento (UE) 2024/573](https://climate.ec.europa.eu/areas-action/fluorinated-greenhouse-gases/climate-friendly-alternatives-f-gases/refrigeration_en), baseado em AR6.
- A carga padrão é 1 kg para todos os fluidos, apenas como cenário de referência; o usuário pode informar uma carga por fluido. O TEWI também usa inicialmente vazamento anual de 10%, vida útil de 10 anos, capacidade de 1 kW e 1.000 h/ano. Não há perdas na instalação nem no fim de vida. Comparações diretas de TEWI dependem dessas hipóteses.
- O fator inicial da rede é 0.0461 kg CO₂/kWh, correspondente à média anual de 2025 do SIN publicada pelo MCTI; ele não se atualiza automaticamente. O campo é editável; escolha o ano e o método adequados ao estudo na [série do MCTI/SIRENE](https://www.gov.br/mcti/pt-br/acompanhe-o-mcti/sirene/dados-e-ferramentas/fatores-de-emissao).
- Para R744, a perda de alta pressão no gas cooler continua fixa em kPa também no cenário ΔTsat, pois o lado alto é transcrítico.
- O compressor do caso-base mantém eficiência isentrópica `eta_is=0.65` e eficiência de motor `eta_motor=0.85`. A análise de faixa não altera nem recalibra esses valores.

## Validação e dados experimentais

`validation.py` carrega os CSVs experimentais completos distribuídos com o projeto: 36 ensaios de Makhnatch et al. (2017) e 9 ensaios de Cabello et al. (2015), para R134a sem IHX. As tabelas de diagnóstico ponto a ponto são geradas por `diagnostico_eficiencias.py` usando CoolProp.

A origem, o recorte, as colunas/unidades e as checagens dos arquivos estão documentados em [DATA_SOURCES.md](DATA_SOURCES.md). O conjunto de nove pontos de Cabello é o recorte sem IHX da Tabela 3; ele está incluído, não excluído.

### Domanski et al. (2005)

A Tabela 4 confirma `eta_is=0.65`, eficiência do motor `0.85`, superaquecimento e sub-resfriamento de 5 K, e perdas de linha equivalentes a 1 K de variação de temperatura de saturação. Reproduzindo o COP elétrico com essas condições, o erro percentual absoluto médio é 4.79% (faixa de 3.53% a 7.10%). O resíduo permanece documentado; os parâmetros não foram ajustados para forçar concordância.

### Makhnatch et al. (2017)

- Os 36 pontos cobrem três temperaturas de condensação, aproximadamente 25, 30 e 35 °C.
- Capacidade dividida pela potência reproduz o COP tabulado com erro percentual absoluto médio de 0.092%.
- A temperatura de sucção não está no CSV utilizado; o diagnóstico a reconstrói como temperatura de evaporação mais superaquecimento. Por isso, a eficiência isentrópica calculada é uma estimativa, não uma medição direta.
- A eficiência isentrópica estimada varia de 42.88% a 62.31% (média 55.12%). As médias são 49.65%, 55.62% e 60.09% para condensação de 25, 30 e 35 °C.
- A eficiência elétrica global calculada a partir de vazão, estados e potência varia de 30.47% a 46.87% (média 40.15%). A coluna `eta_g` do CSV bruto não é atribuída aos autores como variável publicada e não é validação independente.
- Com o compressor de eficiência constante do caso-base, a comparação do COP elétrico nos 36 pontos tem MAPE de 18.37%; por temperatura de condensação, os MAPE são 26.66%, 16.45% e 12.00%. Isso mostra que o caso-base não representa uniformemente esse conjunto experimental; não justifica, por si só, ajustar `eta_is`.

### Cabello et al. (2015)

- O CSV contém nove ensaios de R134a sem trocador interno, com pressões e temperaturas de sucção e descarga medidas; a vazão está em kg/h.
- COP calculado como capacidade/potência difere do COP tabulado em 1.04% de MAPE.
- A eficiência isentrópica calculada a partir dos estados medidos varia de 25.35% a 70.28% (média 50.04%).
- A eficiência elétrica global calculada varia de 20.64% a 40.54% (média 33.67%). O artigo reporta uma faixa global de 23% a 43%; oito pontos ficam nessa faixa e um fica abaixo.
- O compressor hermético real inclui perdas mecânicas e elétricas. A comparação com o compressor idealizado de eficiência constante do RefCycle (MAPE de COP de 49.90% nos nove pontos) serve como diagnóstico de diferença de modelo, não como calibração direta de `eta_is`.

### Como interpretar

Eficiência isentrópica, eficiência elétrica global e COP são grandezas diferentes. A eficiência isentrópica de Makhnatch depende de uma temperatura de sucção reconstruída; as eficiências globais dependem da compatibilidade entre fronteiras de medição de potência e vazão. As comparações indicam limitações do compressor idealizado e das hipóteses do ciclo, não uma validação independente de cada parâmetro. O valor-base `eta_is=0.65` permanece inalterado.

## Sensibilidade e incerteza

`sensitivity.py` calcula índices de Sobol. O arquivo `sobol_45C.csv` registra o cenário anterior com N=256; a aba atual lê `sobol_convergence_45C.csv`, regenerado pelo script `gerar_sobol_convergencia.py` para N=256, 512, 1.024 e 2.048 em 45 °C. O arquivo `sobol_metadata_45C.json` registra as faixas exatas, entradas-base, método SALib, semente, versões das dependências, data de geração e hashes do código e dos resultados. A geração inclui TEWI nas bases GWP AR4 e AR6; a aba usa a mesma base escolhida na barra lateral. COP não depende de GWP e, por isso, seus índices são iguais nas duas opções. Para regenerar ambos os arquivos, rode `python gerar_sobol_convergencia.py` no ambiente do projeto. Com 8 parâmetros e sem S2, cada N requer `N × (8 + 2)` simulações por fluido; por exemplo, 20.480 simulações por fluido em N=2.048. Para acelerar o R744, a grade inicial de busca da pressão alta usa 21 pontos no Sobol e mantém o refinamento contínuo; uma comparação em 20 condições aleatórias diferiu do resultado com 81 pontos em menos de 0,000000000002% no COP. Os resultados incluem S1, ST, suas meias larguras bootstrap de 95% (`S1_conf`, `ST_conf`) e a mudança absoluta de ST em relação ao N anterior (`delta_ST`). Índices continuam condicionados às faixas exploratórias escolhidas, detalhadas no JSON; elas não são incertezas experimentais calibradas.

Na aba **Sensibilidade (Sobol)**, selecione fluido, saída e N para ver S1 e ST com as incertezas. Os dados pré-calculados incluem TEWI com GWP AR4 e AR6; a aba acompanha a base escolhida na barra lateral. Os índices de COP são iguais nas duas bases porque GWP não entra no cálculo do COP. S1 estima o efeito individual; ST inclui o efeito individual e as interações daquele parâmetro com os demais. Uma diferença entre ST e S1 sugere interação agregada, mas não identifica quais pares: isso exigiria calcular S2, com mais simulações. A estabilidade deve ser avaliada observando as mudanças de ST (`ΔST`) conforme N aumenta, junto com os intervalos bootstrap; não há um limite universal de mudança que prove convergência.

A aba **Sensibilidade do ranking** compara separadamente as duas convenções de pressão e varia apenas `eta_is` dentro do intervalo escolhido. O caso-base usa `eta_is=0.65`, valor pontual reproduzido de Domanski et al. (2005). A faixa 0.60–0.80 serve para verificar se o ranking é sensível a essa escolha; ela não foi medida para o compressor do TCC. Os intervalos calculados a partir dos conjuntos de Makhnatch e Cabello pertencem a outros compressores e têm limitações descritas acima, por isso não definem uma distribuição para este modelo. As frequências e a matriz par a par são condicionais a amostras uniformes no intervalo selecionado: por exemplo, 100% significa que o resultado ocorreu em todas as amostras simuladas, não que haja 100% de probabilidade na realidade. A função `ranking_robustness` continua disponível para análises exploratórias multivariáveis em Python, usando as faixas ilustrativas de `refcycle.py`.

## Aplicativo em contêiner

```bash
docker build -t refcycle .
docker run -p 8501:8501 refcycle
```

O `Dockerfile` respeita a variável `PORT` e inclui as tabelas experimentais e os resultados Sobol usados pelo app. Para publicar sem configurar um servidor, o app pode ser ligado a um repositório GitHub e implantado no [Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy). Para serviços de contêiner, o projeto também pode ser executado com Docker em plataformas como Cloud Run ou Render.

## Pendências científicas

- Justificar as faixas de incerteza de ciclo e ambiente com fontes adequadas.
- Justificar a base GWP100 escolhida (AR4 ou AR6) e a fonte do fator de emissão elétrica.
- Substituir a carga igual para todos os fluidos por cargas específicas defensáveis, se os dados estiverem disponíveis.
- Descrever explicitamente as fronteiras de medição e as limitações de cada comparação experimental.

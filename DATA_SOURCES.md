# Proveniência dos dados e validação

Este arquivo registra quais observações estão distribuídas com o RefCycle, o
recorte usado e as unidades transcritas. Os CSVs não representam uma nova
campanha experimental e não devem ser tratados como medições do equipamento do
TCC.

## Makhnatch et al. (2017)

- Referência: Makhnatch, P.; Mota-Babiloni, A.; Khodabandeh, R. “Experimental
  study of R450A drop-in performance in an R134a small capacity refrigeration
  unit.” *International Journal of Refrigeration* (2017).
  [DOI: 10.1016/j.ijrefrig.2017.08.010](https://doi.org/10.1016/j.ijrefrig.2017.08.010)
- Arquivo: `makhnatch_2017_r134a.csv`.
- Recorte: 36 ensaios de referência de R134a (três temperaturas de condensação,
  aproximadamente 25, 30 e 35 °C). O artigo também estuda R450A, que não faz
  parte deste CSV.
- Colunas: `t_evap_c`, `t_cond_c`, `superheat_k`, `subcooling_k`, `t_disc_c`,
  `t_amb_c` em °C (superaquecimento/sub-resfriamento em K); `mass_flow_g_s` em
  g/s; `capacity_w` e `power_w` em W; `cop_pub` adimensional; `PR` adimensional;
  `eta_g` é mantida como campo bruto transcrito, mas não é atribuída ao artigo
  como resultado publicado nem usada como validação independente.
- Checagem reproduzida: `capacity_w / power_w` versus `cop_pub` tem MAPE de
  0,092%. Como o arquivo não fornece temperatura de sucção, a estimativa de
  eficiência isentrópica reconstrói esse estado usando temperatura de
  evaporação mais superaquecimento.

## Cabello et al. (2015)

- Referência: Cabello, R. et al. “Experimental comparison between R152a and
  R134a working in a refrigeration facility equipped with a hermetic
  compressor.” *International Journal of Refrigeration* (2015).
  [DOI: 10.1016/j.ijrefrig.2015.06.021](https://doi.org/10.1016/j.ijrefrig.2015.06.021)
- Arquivo: `cabello_2015_r134a_sem_ihx.csv`.
- Recorte: os nove registros de R134a **sem trocador interno (sem IHX)** da
  Tabela 3. Não são apenas três registros e o conjunto não está excluído. Os
  resultados com IHX e os ensaios de R152a não estão neste arquivo.
- Colunas: `t_evap_c`, `t_cond_c`, `t_suc_c`, `t_suf_c`, `t_disc_c` e `t_env_c`
  em °C; pressões `p_evap_mpa` e `p_cond_mpa` em MPa; superaquecimento e
  sub-resfriamento em K; `qevap_w`, `qcond_w`, `power_w` e `capacity_w` em W;
  `mass_flow_kg_h` em kg/h; `cop_pub` adimensional.
- Checagem reproduzida: capacidade dividida pela potência versus COP publicado
  tem MAPE de 1,04%. A comparação do compressor hermético real com o compressor
  idealizado do RefCycle é diagnóstica e não calibra diretamente `eta_is`.

## Domanski et al. (2005)

- Referência: Domanski, P. A.; Yashar, D.; Kim, M. “Performance of a finned-tube
  evaporator optimized for different refrigerants and its effect on system
  efficiency.” *International Journal of Refrigeration* (2005).
  [DOI: 10.1016/j.ijrefrig.2005.02.003](https://doi.org/10.1016/j.ijrefrig.2005.02.003)
- Os valores usados na reprodução estão transcritos em `validation.py` a partir
  da Tabela 4; não há CSV externo para esse conjunto no projeto.
- A tabela confirma `eta_is=0.65`, `eta_motor=0.85`, superaquecimento e
  sub-resfriamento de 5 K e perdas equivalentes a 1 K de ΔTsat. A reprodução do
  COP elétrico tem MAPE de 4,79%; o resíduo é mantido e não foi ajustado.

## Arquivos diagnósticos

`diagnostico_makhnatch.csv` e `diagnostico_cabello.csv` são saídas calculadas
por `diagnostico_eficiencias.py`; não são dados brutos publicados. A diferença
entre eficiência isentrópica, eficiência elétrica global e COP, e as
limitações de fronteira de medição, estão descritas no README.

## Sobol

A proveniência do arquivo `sobol_convergence_45C.csv` está em
`sobol_metadata_45C.json`: versão do modelo, data UTC, versões das bibliotecas,
semente, método, número de amostras, parâmetros-base, faixas de entrada e
hashes SHA-256 dos arquivos de código e do próprio CSV. As faixas são
exploratórias, não distribuições de incerteza experimental. Veja também a
seção “Sensibilidade e incerteza” do README.

## Uso e atribuição

As transcrições são oferecidas para permitir a reprodução das análises deste
projeto. A licença MIT cobre o código do RefCycle; ela não substitui as
condições de reutilização dos artigos e dados de terceiros. Consulte as
publicações originais para qualquer redistribuição ou citação acadêmica.

# Radar de Bugs — versão móvel e nuvem

Projeto independente. Não se conecta ao NOVORA.

## O que esta versão entrega
- Painel web responsivo e instalável como PWA no Android.
- Coleta automática dos feeds públicos a cada 15 minutos via GitHub Actions.
- Histórico próprio por produto, com uma observação por dia (ou quando o preço muda).
- Filtro conservador: preço até R$ 500, queda mínima de 65% contra mediana e pelo menos cinco dias anteriores de histórico.
- Notificação push via ntfy.sh, opcional e gratuita, sem API paga.
- Histórico e painel publicados no GitHub Pages.

## Limitações importantes
- O histórico começa vazio. Não há como afirmar que um preço é erro real até acumular histórico confiável.
- Google News e Reddit são fontes de descoberta, não fontes de preço validado.
- O feed Promo Magpie informa que os cupons não são testados no checkout.
- Nenhum feed cobre todas as lojas brasileiras.
- O sistema não confirma automaticamente vendedor, estoque, frete para Sorocaba ou preço final no checkout.
- GitHub Actions agenda a cada 15 minutos, mas o início pode atrasar por carga da plataforma. Não é monitoramento em tempo real.
- O parser do feed JSONL comprimido é genérico; se o esquema do provedor mudar ou for diferente, essa fonte pode não render produtos até adaptar o parser.

## Configuração na nuvem (sem API paga)
1. Crie um repositório **público** no GitHub chamado `radar-bugs-mobile`.
2. Envie todos os arquivos desta pasta para a branch `main`, mantendo a estrutura de pastas.
3. Em Settings → Actions → General, habilite permissões de escrita para workflows (Read and write permissions).
4. Em Settings → Pages, selecione `GitHub Actions` como fonte de publicação.
5. (Opcional, para alertas no celular) Instale o app ntfy no Android. Crie um tópico com nome longo e aleatório, por exemplo 30 caracteres aleatórios. Assine esse tópico no app. Em GitHub → Settings → Secrets and variables → Actions, crie o secret `NTFY_TOPIC` com exatamente o mesmo nome do tópico. Não publique esse nome nem o coloque em arquivo do repositório.
6. Em Actions, execute `Coletar feeds e publicar painel` uma vez manualmente.
7. Abra Settings → Pages e copie o endereço publicado. No Android/Chrome, abra o endereço → menu ⋮ → `Instalar app` ou `Adicionar à tela inicial`.

## Privacidade
O repositório é público para permitir GitHub Pages gratuito. Não coloque dados pessoais, CEP, tokens, senhas ou o tópico ntfy nos arquivos. O painel publica apenas títulos, preços e links públicos de ofertas.

## Execução local para teste
```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
pip install -r requirements.txt
python -m radar.collector
```

## Ajustes
Edite `config.json`. O filtro atual exige cinco dias de histórico anteriores ao preço atual. Aumentar o rigor reduz falsos positivos, mas também reduz a quantidade de alertas.

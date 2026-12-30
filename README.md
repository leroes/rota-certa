# Rota Certa — CNH & Trânsito

Aplicativo web progressivo (**PWA**) offline-first para aprender as leis de trânsito brasileiras (**CTB**) com navegação estilo GPS, trilhas por perfil de usuário e tutor IA socrático.

## Perfis e arquitetura (Schema v2.0.0)

O conteúdo é dirigido por dados (`perfis_config`), permitindo compartilhar regras comuns e expandir facilmente:

- **Ativos:** `PEDESTRE`, `CNH A (Moto)` e `CNH B (Carro)` — com filtros combináveis e métrica adaptada (`Alertas 0/4` no modo só Pedestre; `Pontos CNH 0/20` quando inclui A ou B).
- **Reservados ("Em obras" no mapa):** `CICLISTA`, `ACC`, `C`, `D` e `E`.

## Recursos principais

- **Mapa vetorial estilo GPS** (modos Noturno e Diurno) com desvios opcionais de **Pedestre** e **Moto**.
- **Biblioteca SVG no padrão CONTRAN** (`R-1` a `R-29`, placas amarelas de advertência `A-2a` a `A-33a` e diagramas aéreos).
- **Carregamento de questões em 3 camadas:** `./banco_prod.json` → cache em `localStorage` → banco embutido offline.
- **Blitz adaptativa**, **Garagem** (coleção de placas e revisão de erros) e **Tutor IA socrático** offline-first (com chave da API do Gemini opcional em *Configurações > Avançado*).
- **Privacidade:** progresso e preferências ficam apenas no navegador do usuário (`localStorage`), sem backend obrigatório.

## Estrutura do projeto

```text
rota-certa/
├── index.html             # Aplicação PWA completa
├── manifest.webmanifest   # Metadados de instalação do PWA
├── sw.js                  # Service Worker (cache offline e atualização)
├── icon.svg               # Ícone vetorial principal
├── icon-192.png           # Gerado por gerar_icones.py
├── icon-512.png           # Gerado por gerar_icones.py
├── gerar_icones.py        # Conversor icon.svg -> PNG 192x192 e 512x512
├── banco_questoes.py      # Validador, migrador v1->v2, mesclador e exportador
├── lote_inicial.json      # Lote inicial (v1, revisado: false)
├── lote_pedestres.json    # Lote de pedestres (v2, revisado: false)
└── banco_prod.json        # Gerado após revisão e exportação (opcional)

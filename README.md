# Steel Empire (USA) — Tradução para Português do Brasil (PT-BR) v2.0

Projeto completo de tradução e ROM hacking de **Steel Empire** (*Sega Mega Drive / Genesis*, 1992 — Hot-B / Flying Edge) para **Português do Brasil**, com fonte proporcional (**VWF**), suporte completo a letras minúsculas e acentuação PT-BR, gráficos redesenhados e build 100% reproduzível.

**Créditos:** `Traduções: TheNobre` (adicionado na tela de título e nos créditos finais).

---

## Resumo da Tradução (Relatório)

- **Progresso geral traduzido:** **100%** dos textos jogáveis e gráficos de interface em inglês traduzidos para PT-BR.
- **ROM Base:** `Steel Empire (USA).md` (1 MB — CRC32 `D0E7A0B6` / MD5 `9105A05E3E2E0AE261789FDAFCA676A2`).
- **ROM Gerada:** `Steel Empire (PT-BR).md` (2 MB expandida `0x200000`, checksum Mega Drive `0xE89D` corrigido, CRC32 `80CE6960`).

### O que foi traduzido

| Área / Tela | Detalhes | Tipo | Status |
|---|---|---|---|
| **Tela de Licença / Copyright** | `"Steel Empire"`, `©1992 Acclaim Entertainment, Inc.`, `Todos os Direitos Reservados`, `Programado por HOT-B Co., Ltd.`, `Licenciado por Sega Enterprises Ltd`, `©1992 Flying Edge, Inc.`, `é uma divisão da`, `Acclaim Entertainment, Inc.` | VWF 4bpp (`0x0390+`) + Hook `$26BA8` | 100% |
| **Tela de Título** | `Aperte Start`, `Iniciar`, `Opções` (sprites `$2649E`/`$264AA`) + crédito persistente `Traduções: TheNobre` (linha 26, abaixo de Flying Edge) | VWF 4bpp + Sprites + Hook `$267A2` | 100% |
| **Introdução (5 telas)** | História completa da Era do Aço, Império Motorhead, República de Silverhead, Striker, Zeppelin e bombas relâmpago | VWF metálico + RLE (`$C850`) + Hook 68000 | 100% |
| **Menu de Opções** | `Opções`, `Dificuldade` (`Fácil`, `Normal`, `Difícil`), `Naves`, `Continues`, `Controles` (todos os 12 perfis: `Super Bomba`, `Tiro Esq.`, `Tiro Dir.`, `Tiro`, `Inverter`), `Teste de Som`, `Sair`, `Fase` | VWF metálico + Hook `$24A9A` | 100% |
| **Briefings das Missões (5 fases)** | Todos os diálogos e comunicados pré-fase com acentuação completa, minúsculas e quebra de linha natural | **Motor VWF 68000 em tempo real** (`$293EE`) | 100% |
| **Seleção de Aeronave** | `Tipo: Solo`, `Tipo: Aéreo`, `Velocidade: Alta`, `Velocidade: Baixa`, `Vitalidade`, `Selecione sua nave` (nomes próprios `Striker` e `ZEP-01` mantidos) | VWF 4bpp + Hook `$2C49A` | 100% |
| **Início de Fase (Fases 1–7)** | `FASE 1 INÍCIO` (dígito dinâmico 1–7 preservado) / `BOA SORTE !` no mesmo estêncil verde 16x16 da paleta original | Stencil 16x16 verde + DMA (`$182B6`) + Tilemap (`$18290`) | 100% |
| **Gráficos em Jogo (HUD / Overlay)** | `PAUSE` redesenhado para **`PAUSA`**; `WARNIG!` (erro original) redesenhado para **`ALERTA!`** no mesmo estilo pixel art | Gráficos 4bpp redesenhados (`$2522`) | 100% |
| **Tela de Conclusão de Fase / Bônus** | `FASE VENCIDA!`, `COMPLETO!`, `Sua Pontuação`, `Fase`, `Bônus Total` e todos os 6 tipos de bônus (`Bônus de Fase Concluída`, `Bônus de Nível`, `Bônus de Vida`, `Bônus Sem Mortes`, `Bônus Sem Dano`, `Bônus Sem Super Bomba`) | Stencil 16x16 + VWF metálico + Hook `$2BC6C` | 100% |
| **Melhores Jogadores (Recordes)** | `MELHORES JOGADORES`, `PONTOS`, `NV`, `FASE`, `1º`, `2º`, `3º`, `4º` | Stencil 16x16 + VWF + RLE (`$535BA`) | 100% |
| **Tela de Continue** | `CONTINUAR`, botões `SIM` / `NÃO`, `CRÉDITOS` (contador numérico dinâmico preservado) | Stencil 16x16 + Botões 4bpp redesenhados | 100% |
| **Tela de Game Over** | `FIM DE JOGO` | Stencil 16x16 4bpp redesenhado | 100% |
| **Créditos Finais (8 telas)** | Todos os cargos traduzidos (`Diretor`, `Codiretor`, `Produtor`, `Produtor Executivo`, `Roteiro`, `Música`, `Composição Musical`, `Efeitos Sonoros Especiais`, `Engenheiro de Mixagem`, `Supervisor de Produção`, `Operadores de Câmera`, `Diretor de Fotografia em Locação`, `Artista Conceitual`, `Diretor de Arte`, `Diretor de Cenários`, `Supervisor de Pintura Fosca`, `Supervisor de Maquetes`, `Gerente de Construção`, `Chefe de Efeitos de Animação`, `Fotografia Steadicam(R)`, `Assistência de Tradução`, `Tradução PT-BR: TheNobre`, `Nos Melhores Cinemas`) | VWF 4bpp + RLE (`$C850`) + Hook `$2CC0C` | 100% |

### O que foi mantido no idioma original (intencionalmente)

1. **Nomes próprios** (conforme regra do projeto): `Steel Empire` (logo do título), `Motorhead`, `Silverhead`, `Striker`, `Zeppelin`, `ZEP-01`, `Rahl`, `Liedengel`, `Zektor`, `Damd City`, `Gardandi`, `General Styron`, `Start` (botão do controle) e os nomes dos desenvolvedores nos créditos finais.
2. **Logos de fabricante / cinema**: `SEGA`, `FLYING EDGE`, `CUBE Co., Ltd.`, emblema cinematográfico `CUBE STEREO SR` na tela final de créditos.
3. **Textos não utilizados na ROM americana**: A ROM USA contém resíduos inacessíveis da versão japonesa (`0x02740A` "THUNDER IMAMIO" e `0x02591C` "YOUR RECORD" / `0x0CFAEA` créditos em japonês), que não são chamados no fluxo normal da versão americana.

---

## Arquitetura Técnica

- **Expansão de ROM:** Expandida de 1 MB (`0x100000`) para 2 MB (`0x200000`), com atualização do cabeçalho Mega Drive (`0x1A4 = 0x001FFFFF`) e recálculo do checksum de 16 bits (`0x18E`).
- **Fonte Proporcional (VWF) PT-BR:** Fonte 8x8 proporcional desenhada sob medida em [scripts/vwf_font.py](scripts/vwf_font.py) com tabela de larguras (2–7 px), letras maiúsculas e minúsculas e todos os acentos do português (`á à â ã é ê í ó ô õ ú ç Á À Â Ã É Ê Í Ó Ô Õ Ú Ç º ª`), além de gerador de banners metálicos 16x16 em estilo estêncil.
- **Motor VWF 68000 em Tempo Real:** Implementado em [scripts/m68k_asm.py](scripts/m68k_asm.py) (alocado em `0x100000+` e verificado integralmente via Capstone), renderizando glifos 1bpp proporcionais diretamente em tiles 4bpp na VRAM livre (`0x0360+`) durante os briefings das missões, preservando som de digitação, velocidade e aceleração por botão.
- **Compressão Nativa Verificada:** [scripts/se_codec.py](scripts/se_codec.py) implementa decodificação e recodificação exata dos dois formatos proprietários da Hot-B (`$002522` para tiles 4bpp e `$00CA5E` RLE para tilemaps), com verificação round-trip byte a byte.

---

## Estrutura do Projeto

```text
.
├── LEIA-ME.txt                  # Passo a passo de aplicação dos patches
├── README.md                    # Relatório técnico e de tradução
├── tables/
│   └── translation_ptbr.tsv     # Tabela mestre de tradução (TSV editável)
├── scripts/
│   ├── build.py                 # Compilador determinístico da ROM + previews PNG
│   ├── graphics_builder.py      # Gerador de gráficos, texturas e tilemaps PT-BR
│   ├── m68k_asm.py              # Emissor 68000 (hooks + motor VWF em tempo real)
│   ├── make_patches.py          # Gerador e validador de patches .xdelta/.bps/.ips
│   ├── se_codec.py              # Codec nativo de tiles ($2522) e tilemaps ($CA5E)
│   └── vwf_font.py              # Fonte proporcional VWF PT-BR + estêncil 16x16
└── release/
    ├── Steel_Empire_PTBR_v2.xdelta
    ├── Steel_Empire_PTBR_v2.bps
    └── Steel_Empire_PTBR_v2.ips
```

## Novidades da v2.0 (Ajustes)

- **Tela de Título:** Corrigido o menu de sprites `START` / `OPTION` (`$02649E` / `$0264AA`) para **`Iniciar`** / **`Opções`** em VWF e corrigido o gancho do crédito **`Traduções: TheNobre`** (`$0267A2`, exibido persistentemente na linha 26 abaixo do logo Flying Edge em ambos os fluxos de entrada da tela de título).
- **Início de Fase (`STAGE X START / GOOD LUCK !`):** Traduzido para **`FASE X INÍCIO`** / **`BOA SORTE !`** em estêncil verde 16x16 idêntico à paleta original, preservando os dígitos dinâmicos de todas as 7 fases (`$017FB4` ajustado para `$00FF1864`).
- **Tela de Licença / Copyright (`$026BA8`):** Textos em inglês traduzidos para PT-BR em VWF (`Todos os Direitos Reservados`, `Programado por HOT-B Co., Ltd.`, `Licenciado por Sega Enterprises Ltd`, `é uma divisão da`), com glifo `©` adicionado à fonte VWF.

## Como Recompilar (para futuras revisões v2, v3...)

Requisitos: Python 3.10+, `pillow`, `capstone` e `xdelta3` no PATH. Coloque `Steel Empire (USA).md` na raiz do projeto e execute:

```bash
python scripts/build.py
python scripts/make_patches.py
```

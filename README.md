# Vértice 3D

Motor local de modelagem e animação para agentes de IA. Um agente envia uma cena JSON ou uma mudança parcial, recebe métricas e escolhe quando gerar arquivos. O Blender roda em segundo plano. As interfaces são MCP por entrada e saída padrão, CLI e API Python. Nenhuma operação exige janela, conta ou chave de API.

O agente que decide o que criar continua externo. O Vértice não chama modelos generativos nem converte comandos em linguagem natural por conta própria. O custo de tokens desse agente depende do provedor. O orçamento interno limita amostras de renderização, sem converter essas amostras em créditos.

## Atlas · Planetário mecânico

![Planetário Atlas com anéis dourados e um planeta azul em uma base graduada](demo/Atlas.png)

[Ver animação de 3 s](demo/Atlas.mp4) · [Modelo GLB](demo/Atlas.glb) · [Cena Blender](demo/Atlas.blend) · [Descrição JSON](examples/atlas.json)

A cena usa 35 declarações para gerar 246 malhas. Para mudar o raio do planeta, o agente envia apenas `{"objects":{"planet":{"radius":1.05}}}`. O [esquema JSON](scene.schema.json) descreve os campos aceitos.

## Tronquinho · personagem com esqueleto

![Tronquinho, personagem de madeira com taco, em quatro vistas](demo/Tronquinho.png)

[Ver as animações](demo/Tronquinho.mp4) · [Visualizador 3D interativo](https://gabsherex.github.io/vertice3d/) · [Modelo GLB](demo/Tronquinho.glb) · [Cena Blender](demo/Tronquinho.blend) · [Gerador](examples/tronquinho.py)

O personagem é feito só de malhas poligonais próprias (cerca de 25 mil vértices). O tronco é esculpido vértice a vértice com órbitas, nariz, bochechas e o sulco do sorriso. Também há pernas com joelhos, pés com cinco dedos, mãos com dedos curvados e o taco. Um `rig` de 17 ossos deforma as malhas com pesos de skin. Ele tem cinco animações: Parado, Andar, Rebatida, Pular e Acenar. O GLB leva o esqueleto e uma animação por clipe, e a página HTML tem um botão para cada clipe e outro que mostra os ossos.

O segundo exemplo usa [operações booleanas](examples/flange.json) para criar uma [peça com cinco furos em STL](demo/Flange.stl).

## Instalação

Para trabalhar com o Codex, consulte as [instruções do projeto e a regra de modelagem de personagens](AGENTS.md). Todo personagem exige uma malha poligonal própria. Uma montagem de primitivas por si só é insuficiente.

Ambiente testado com Linux, Python 3.12, Pydantic 2.13, Blender 4.3.2 e MCP 1.29. Para a CLI, basta Python 3.10 ou superior e Pydantic 2.10 ou superior da série 2. A geração usa o Blender 4.3 em segundo plano, pelo executável ou pelo módulo `bpy`. Para renderização e exportação, confira o suporte a Cycles, glTF e FFmpeg para MP4.

Na pasta do projeto, instale em um ambiente virtual. Para incluir o servidor MCP, use `python -m pip install '.[mcp]'`. Para instalar apenas o núcleo, use `python -m pip install .`. Com as dependências já instaladas, os exemplos também funcionam diretamente da pasta do projeto.

```sh
python -m vertice guide
python -m vertice check examples/flange.json
```

### Blender no Codex

**1. Verifique o ambiente.** No terminal Linux, execute os comandos abaixo a partir da raiz do projeto, com as dependências do Vértice instaladas.

```sh
command -v blender
python -c 'from vertice.api import runtime; print(*runtime())'
```

O primeiro comando procura o executável no `PATH`. O segundo mostra o motor que o Vértice usará. No Debian 13 do Codex, o resultado testado foi `blender /usr/bin/blender`. Com um executável funcional, siga para o passo 3. Com o módulo `bpy` já configurado, siga direto para o passo 4. Se uma variável apontar para um arquivo inexistente, corrija o caminho antes de repetir o teste.

**2. Instale somente se necessário.** No Debian 13, com acesso administrativo, use o gerenciador de pacotes. A versão instalada depende do repositório da distribuição. Se já estiver como `root`, omita `sudo`.

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends blender
```

Sem acesso administrativo, siga a [opção com o módulo Python](#sem-o-executável-do-blender-módulo-bpy).

**No Windows**, baixe o instalador do [site oficial](https://www.blender.org/download/), execute o arquivo e conclua a instalação. No PowerShell, ajuste o caminho à pasta da versão instalada, confira a versão e siga para o passo 4.

```powershell
$env:BLENDER = 'C:\Program Files\Blender Foundation\Blender 4.3\blender.exe'
& $env:BLENDER --version
```

**3. Teste o executável em segundo plano.** Este exemplo usa o caminho confirmado no Debian. Se o Blender estiver em outro local, substitua o caminho pelo resultado de `command -v blender`. O `export` vale para a sessão atual e tem prioridade sobre `VERTICE_PYTHON`.

```sh
export BLENDER=/usr/bin/blender
"$BLENDER" --version
"$BLENDER" -b --factory-startup -t 2 --python-exit-code 1 --python-expr "import bpy; print('Blender OK', bpy.app.version_string)"
```

O teste imprime `Blender OK` e a versão sem abrir uma janela. Para executar um script, troque `--python-expr` e a expressão por `--python caminho/do/script.py`.

**4. Confirme a integração.** Tanto com o executável quanto com o módulo `bpy`, gere uma peça de teste.

```sh
python -m vertice build examples/flange.json --to stats,stl --budget 0
```

Confira `"ok":true`, a versão em `blender` e o arquivo indicado em `files.stl`. Para abrir uma cena na interface gráfica, use **File → Open**, selecione o arquivo `.blend` e pressione a barra de espaço para reproduzir a animação.

### Sem o executável do Blender (módulo `bpy`)

Em ambientes de nuvem ou sem interface, o Blender pode rodar como módulo Python. Use Python 3.11 e instale `python -m pip install '.[bpy]'` (ou `pip install bpy==4.3.0`). O Vértice escolhe o motor nesta ordem: `BLENDER` (executável), `VERTICE_PYTHON` (um Python com `bpy`), `blender` no PATH e, por último, o próprio Python atual se ele importar `bpy`.

```sh
uv venv -p 3.11 .venv && uv pip install -p .venv/bin/python '.[bpy]'
VERTICE_PYTHON=.venv/bin/python python -m vertice build examples/flange.json --to stats,stl --budget 0
```

Após a instalação, o comando `vertice` equivale a `python -m vertice`. Os comandos de trabalho escrevem uma resposta JSON em stdout. Sucesso retorna código 0 e erros retornam 2 com `error`, `message` e, quando aplicável, `path`. Os logs de progresso do Blender ficam fora do contexto da IA.

## Fluxo curto para agentes

```sh
# Criar sem substituir uma cena que já exista
vertice edit roda.json '{"objects":{"aro":{"type":"torus","tube":0.15,"mat":"#08c7bf"}}}' --rev new

# Inspecionar só o valor desejado e alterar um parâmetro
vertice get roda.json /objects/aro/tube
vertice edit roda.json '{"objects":{"aro":{"tube":0.2,"spin":[360,0,0]}}}'

# Avaliar a malha sem gerar pixels, conferir 4 vistas numa imagem e só então pedir uma saída
vertice build roda.json --target aro --frame 12
vertice build roda.json --to preview
vertice check roda.json --to png,glb --quality auto --budget 2
vertice build roda.json --to png,glb --quality auto --budget 2
```

- `guide` mostra a sintaxe mínima. Consulte `guide shapes`, `guide mods`, `guide motion`, `guide studio` ou `guide output` quando necessário. `schema` emite o JSON Schema integral para validação de ferramentas.
- `get` devolve IDs e revisão. Um JSON Pointer seleciona um campo da descrição original. O ponteiro vazio devolve a cena inteira.
- `edit` recebe JSON, `@arquivo.json` ou `-` para stdin. Usa JSON Merge Patch (RFC 7396). Objetos se combinam, listas são substituídas e `null` remove um campo. A gravação é atômica após validação. Passe `--rev` com a revisão anterior para detectar conflitos entre agentes. Ao trocar o tipo de uma peça, remova também campos incompatíveis.
- `check` valida e estima o trabalho sem abrir o Blender. `get`, `check` e `build` aceitam `-` no lugar do arquivo da cena.
- `build` sem `--to` devolve apenas estatísticas. `--target ID` seleciona uma peça, suas cópias e descendentes nas estatísticas. As exportações continuam incluindo o modelo inteiro. `--out` escolhe o diretório de cache e arquivos. `--timeout` limita cada execução do Blender a 600 s por padrão.

## MCP local

Configure o cliente com o caminho absoluto do Python que tem o pacote instalado. Reserve uma pasta para as cenas e saídas do agente.

```json
{
  "mcpServers": {
    "vertice3d": {
      "command": "/projetos/vertice3d/.venv/bin/python",
      "args": ["-m", "vertice", "mcp", "--root", "/projetos/cenas", "--budget", "60"]
    }
  }
}
```

As quatro ferramentas são `guide`, `get`, `edit` e `build`. Cada `name` identifica um arquivo `name.json` dentro da pasta. O servidor não aceita caminhos como nomes de cena. Um cliente pode reduzir o orçamento por chamada. O teto é definido na inicialização do servidor.

| Ferramenta | Exemplo de argumentos |
|---|---|
| `guide` | `{"topic":"shapes"}` |
| `build` | `{"name":"demo","formats":"preview"}` |
| `edit` | `{"name":"demo","rev":"new","patch":{"objects":{"a":{"type":"box"}}}}` |
| `get` | `{"name":"demo","pointer":"/objects/a"}` |
| `build` | `{"name":"demo","formats":"stats,glb","check":true}` |
| `build` | `{"name":"demo","formats":"stats,glb","budget":0}` |

O transporte usa stdio. O SDK MCP usa asyncio e precisa de comunicação local entre threads. Em ambientes que bloqueiam esse recurso, use a CLI. A pasta do servidor deve ser dedicada e confiável. Os limites e a validação reduzem trabalho acidental. Para executar entradas hostis de terceiros, isole o processo e aplique cotas de CPU, memória e armazenamento no sistema operacional.

## Orçamento e qualidade

| Perfil | Maior lado | Amostras máximas |
|---|---:|---:|
| `draft` (padrão) | 480 px | 4 |
| `standard` | 1.280 px | 48 |
| `final` | 4.096 px | 1.024 |
| `auto` | maior perfil que cabe na estimativa inicial | conforme o perfil |

Os valores são tetos. A cena define o tamanho e a amostragem desejados em `render.size` e `render.samples` (padrão 1.280 × 960 e 48). O perfil limita os dois e arredonda dimensões para valores pares, com mínimo de 16 px. A geometria conserva os mesmos segmentos em todos os perfis. Cycles usa CPU, amostragem adaptativa a partir de 16 amostras e redução de ruído quando a compilação oferece OpenImageDenoise.

**Unidade de orçamento** — `mp_samples = (largura × altura × amostras × quadros solicitados + pixels de textura GLB) / 1.000.000`. O teto padrão é 300 por chamada. PNG conta um quadro, MP4 conta a animação e as duas saídas juntas somam ambos. Cada textura opcional do GLB conta uma amostra por pixel. `check` calcula a estimativa sem cache. Se nenhum perfil couber, `within_budget` será falso. `build` desconta acertos do cache antes de recusar o trabalho excedente. A estimativa não mede tempo, memória, energia ou preço da IA.

Os arquivos ficam em `out/<hash>/scene.ext`, ou em `.vertice` no servidor. A resposta contém os caminhos absolutos. O cache considera a cena normalizada, o motor, a saída e os parâmetros aplicáveis. Verifica SHA-256 antes de reaproveitar arquivos. Repetir a mesma saída pode custar zero amostras novas. Uma edição gera nova revisão e recalcula a cena. A economia do patch está no tamanho da mensagem enviada pelo agente. Não há descarte automático do cache.

## Descrição da cena

O único campo obrigatório na raiz é `objects`. O eixo vertical é Z, a unidade é o metro e os ângulos estão em graus. IDs de até 48 caracteres começam com uma letra ASCII e aceitam letras, números, hífen e sublinhado. Cores usam sRGB `#RRGGBB`.

| Campo | Significado |
|---|---|
| `type` | `box`, `sphere`, `ico`, `cylinder`, `cone`, `plane`, `torus`, `extrude`, `lathe`, `tube`, `horn`, `mesh`, `group`, `rig`, `instance` ou `particles` |
| `p`, `r`, `s` | posição XYZ, rotação Euler XYZ e escala positiva (vetor ou escalar), locais ao `parent` |
| `mat` | cor direta ou ID em `mats`. O material aceita `color`, `metal`, `rough`, `emit`, `pattern` (`noise`, `bands`, `dots` ou `cracks`), `second`, `frequency`, `bump` e `jitter` |
| `role` | `model` por padrão. `stage` participa do render e do BLEND. `tool` é um operando booleano invisível no render. Ambos ficam fora das exportações de geometria |
| `mods` | sequência ordenada de `bevel`, `shell`, `subdiv`, `array`, `mirror`, `displace` (relevo de ruído com `strength` e `scale`), `union`, `intersect` ou `subtract`. Operações booleanas referenciam `with_id` |
| `repeat` | inclui a peça original nas `n` cópias, com `step` XYZ ou `arc` em graus em torno de Z do pai. No arco, a cópia i gira i × arc / n |
| `instance` | `of` referencia uma forma existente, compartilha a malha e copia os modificadores. Pode ter material e transformação próprios |
| `keys` | trilhas de `p`, `r` ou `s`. Cada chave é `[quadro,x,y,z]`. `ease` aceita `linear`, `smooth`, `step`, os presets `back`, `out-back`, `in-back` ou uma curva CSS `[x1,y1,x2,y2]` (x entre 0 e 1; y fora de 0–1 gera antecipação e overshoot) |
| `spin` | soma uma rotação XYZ até o quadro `frames+1` para fechar um ciclo. Use um grupo pai para animar conjuntos repetidos |
| `rig` | esqueleto com `bones`, `actions` (clipes), `play` (sequência da linha do tempo), `fade` e `show`. Veja [Esqueleto e animação](#esqueleto-e-animação) |
| `skin` | numa forma, liga a malha a um `rig`: `{"rig":"esqueleto","bones":[...],"weights":"nearest","blend":0.02}` |
| `bone` | com `parent` apontando para um rig, prende a peça rigidamente a um osso (ex.: o taco na mão) |
| `particles` | pontos 3D instanciados com `n`, `spread`, `velocity`, `gravity` em Z, `radius` e `life` em quadros. A raiz `seed` controla a distribuição |

`horn` é um tubo afunilado ao longo de um arco: `radius` na base, `top` na ponta, `length`, `curve` em graus (dobra para +X local), `segments` e `rings`. Serve para chifres, chamas, caudas e pontas de chapéu dobradas.

`lathe.profile` recebe pares [raio, altura] ordenados de baixo para cima. Passe pelo eixo nas pontas para formar tampas ou use `closed:true` para fechar um perfil anular. `extrude.points` define um polígono simples XY centralizado em Z. `tube.points` recebe posições 3D e aceita `curved` e `closed`. O fechamento é implícito, sem repetir o primeiro ponto. Em `mesh`, cada face referencia índices a partir de zero, em ordem anti-horária vista do exterior.

`lowpoly:true` deixa as faces chapadas e aplica `jitter` 0,12 por padrão: cada face recebe um tom levemente diferente, gravado como cor de vértice e exportado no GLB (`COLOR_0`). `jitter` no material ajusta ou desliga (0). Padrões `dots` (pintas) e `cracks` (rachaduras) usam `second` como cor das pintas ou linhas. Com `texture` (128 a 1024) em qualquer forma com padrão, a cor é assada numa textura do GLB.

`style:"toon"` troca o sombreamento realista por faixas chapadas de cel shading, iluminadas pela primeira luz, com as cores hex exatas e fundo na cor de `world`. `outline` (0 a 10) desenha um contorno de tinta por casco invertido, com largura constante na tela (proporcional à distância da câmera) nos renders (PNG, MP4, prévia e BLEND). O contorno nunca entra nas estatísticas nem nas exportações de geometria.

O tempo vai de 1 a `frames` (48 por padrão), a `fps` quadros/s (24 por padrão). A câmera aceita posição, `look` como vetor ou ID rastreado, `lens` em mm, `ortho`, `fstop` e `path`. Luzes podem ser `area`, `point` ou `sun`. A cena já inclui iluminação de estúdio se `lights` for omitido. `fx.glow` é o limiar de brilho, `fx.mist` controla névoa por profundidade e `fx.blur` é a abertura temporal em quadros.

## Esqueleto e animação

Um objeto `"type": "rig"` cria uma armature do Blender. Cada osso tem `head` e `tail` no espaço do rig, além de `parent`, `roll` em graus e `deform`. Use `deform: false` para ossos de controle, como a raiz. Os IDs aceitam letras, números, `_` e `-`, então use `coxa_L` em vez de `coxa.L`.

```json
{"objects": {
  "esqueleto": {"type": "rig", "bones": {
      "quadril": {"head": [0, 0, 0.6], "tail": [0, 0, 0.9]},
      "coxa_L": {"head": [0.1, 0, 0.6], "tail": [0.1, 0, 0.3], "parent": "quadril"}},
    "actions": {"Andar": {"frames": 24, "ease": "smooth", "bones": {
      "coxa_L": {"r": [[1, -25, 0, 0], [13, 25, 0, 0], [25, -25, 0, 0]]}}}},
    "play": ["Andar"]},
  "perna": {"type": "mesh", "vertices": [], "faces": [],
            "skin": {"rig": "esqueleto", "bones": ["coxa_L"], "blend": 0.02}},
  "taco": {"type": "mesh", "vertices": [], "faces": [], "parent": "esqueleto", "bone": "coxa_L"}
}}
```

- **Clipes.** `actions` guarda até 64 clipes. Cada um tem `frames`, `ease` e trilhas `p`, `r` e `s` por osso, no formato `[quadro,x,y,z]`, de 1 a `frames+1`. Para um ciclo fechado, repita a pose do quadro 1 em `frames+1`. Ossos sem trilha ficam na pose de repouso.
- **Eixos.** Com `axes: "rig"` (padrão), `r` é uma rotação XYZ em graus nos eixos do rig, em torno da cabeça do osso, e acompanha o osso pai. Com Z para cima e a frente em −Y, +X leva um membro pendurado para trás e −X para a frente. +Z gira a frente para +X. `p` é um deslocamento nos eixos do rig. Com `axes: "bone"`, os valores ficam no espaço de pose do Blender. Mantenha chaves vizinhas a menos de 180° uma da outra.
- **Skin.** `skin` liga uma forma ao rig. Uma malha com skin fica no espaço do rig e não leva `parent`. `weights: "nearest"` calcula pesos pela distância aos segmentos dos ossos, com até quatro ossos por vértice. `blend`, em metros, controla a suavidade nas articulações. Um vértice além da ponta de um osso pertence ao osso seguinte, por isso o calcanhar segue o pé e não a canela. `auto` usa o calor do Blender e `envelope` usa os envelopes. Nos três modos, `bones` limita os ossos que deformam a malha, e um vértice sem peso recebe o peso mais próximo.
- **Peças rígidas.** Com `parent` igual ao rig e `bone`, a peça segue o osso sem deformar. Vértices e `p/r/s` ficam no espaço do rig, na pose de repouso.
- **Linha do tempo.** `play` enfileira clipes para `png`, `mp4`, `preview` e `stats --frame`, com `fade` quadros de transição entre eles. Sem `play`, toca o primeiro clipe. `show: true` desenha octaedros laranja nos ossos, só nos renders.
- **Exportação.** O GLB leva esqueleto, `JOINTS_0` e `WEIGHTS_0`, com uma animação por clipe e o nome do clipe. O HTML mostra um botão por clipe, com transição suave, e um botão **Ossos**. O BLEND guarda a armature, os grupos de vértices, as actions e as faixas NLA.
- **Verificação.** `stats` com `--frame N` mede a pose deformada. Confira quadros entre as chaves para achar esticamentos ou peças soltas.

## Formatos e limites

- `stats` mede vértices, triângulos, limites XYZ globais e faces degeneradas após modificadores. `boundary_edges` conta arestas com uma face. `nonmanifold_edges` conta arestas com quantidade de faces diferente de dois, incluindo as abertas. É um diagnóstico topológico parcial. Autointerseções, orientação e tolerâncias de fabricação exigem verificação específica.
- `blend` guarda a cena nativa com câmera, luzes, materiais, modificadores e efeitos. `png` grava o quadro escolhido, com alfa opcional. `mp4` grava H.264 sem áudio e sem transparência.
- `glb` reúne as transformações em um clipe, inclui a pose de fechamento e usa materiais PBR. Para preservar um padrão de cor, defina `texture` como 128, 256, 512 ou 1024 na forma. Sem `texture`, o padrão vira a cor base. Relevo procedural, iluminação do estúdio, névoa e brilho de composição permanecem no BLEND e nos renders. Mantenha operandos booleanos fixos em relação à peça ao animar, pois a malha no GLB é estática.
- `preview` grava `preview.png` (512 × 512) com quatro vistas automáticas do modelo inteiro: frente, três quartos, lado e de cima. A câmera se enquadra sozinha pelos limites da geometria. É a verificação visual mais barata para um agente: uma imagem pequena no lugar de vários renders. Custa 4 × 256² × até 8 amostras.
- `html` grava `scene.html`: uma página Three.js autônoma com o GLB embutido em base64, controles de órbita e a animação tocando. Com `style:"toon"` usa `MeshToonMaterial` e com `outline` usa `OutlineEffect`. Carrega o three.js 0.170 do jsDelivr.
- `obj` inclui `scene.mtl` na mesma pasta. `stl` é binário e não registra a unidade física. Ambos exportam o quadro escolhido.
- São aceitos até 2 MB por JSON, 1.024 objetos declarados, 2.048 após expansão, 3 milhões de triângulos estimados e 3.600 quadros. O custo dos modificadores é aproximado. A contagem real do modelo é conferida após a avaliação. A cena é reconstruída em um processo com scripts automáticos desativados e sem código fornecido pelo agente.

Esta versão trabalha com o subconjunto declarado no esquema. Inclui esqueletos, skin e clipes de animação por osso. Não inclui importação de cenas externas, escultura interativa, cinemática inversa, shape keys ou simulação de fluidos.

## Reproduzir os exemplos

```sh
vertice build examples/atlas.json --to stats,glb,blend,png --quality final
vertice edit video.json @examples/atlas.json --rev new
vertice edit video.json @examples/video.patch.json
vertice build video.json --to mp4 --quality standard --timeout 1000
vertice build examples/flange.json --to stats,stl,obj --budget 0
python examples/tronquinho.py
vertice build examples/tronquinho.json --to preview,glb,html,blend --quality standard --budget 2000
vertice build examples/tronquinho.json --to mp4 --quality standard --budget 5000 --timeout 3000
python -m unittest discover -s tests -v
```

O planetário tem 35 declarações, 72 quadros e duas texturas opcionais. A peça de cinco furos demonstra ferramentas booleanas e matrizes. A suíte inclui testes do contrato, edição concorrente, validação dos arquivos e uma sessão MCP por stdio. Testes de integração indicam quando uma dependência não está disponível.

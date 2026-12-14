# Vértice 3D

Motor local de modelagem e animação para agentes de IA. Um agente envia uma cena JSON ou uma mudança parcial, recebe métricas e escolhe quando gerar arquivos. O Blender roda em segundo plano. As interfaces são MCP por entrada e saída padrão, CLI e API Python. Nenhuma operação exige janela, conta ou chave de API.

O agente que decide o que criar continua externo. O Vértice não chama modelos generativos nem converte comandos em linguagem natural por conta própria. O custo de tokens desse agente depende do provedor. O orçamento interno limita amostras de renderização, sem converter essas amostras em créditos.

## Atlas · Planetário mecânico

![Planetário Atlas com anéis dourados e um planeta azul em uma base graduada](demo/Atlas.png)

[Ver animação de 3 s](demo/Atlas.mp4) · [Modelo GLB](demo/Atlas.glb) · [Cena Blender](demo/Atlas.blend) · [Descrição JSON](examples/atlas.json)

A cena usa 35 declarações para gerar 246 malhas. Para mudar o raio do planeta, o agente envia apenas `{"objects":{"planet":{"radius":1.05}}}`. O [esquema JSON](scene.schema.json) descreve os campos aceitos.

O segundo exemplo usa [operações booleanas](examples/flange.json) para criar uma [peça com cinco furos em STL](demo/Flange.stl).

## Instalação

Ambiente testado com Linux, Python 3.12, Pydantic 2.13, Blender 4.3.2 e MCP 1.29. Para a CLI, basta Python 3.10 ou superior e Pydantic 2.10 ou superior da série 2. A geração requer o executável do Blender 4.3 com Cycles, exportador glTF e suporte a FFmpeg para MP4. O Blender é instalado separadamente. O pacote Python usa o executável encontrado no PATH ou na variável `BLENDER`.

Na pasta do projeto, instale em um ambiente virtual. Para incluir o servidor MCP, use `python -m pip install '.[mcp]'`. Para instalar apenas o núcleo, use `python -m pip install .`. Com as dependências já instaladas, os exemplos também funcionam diretamente da pasta do projeto.

```sh
python -m vertice guide
python -m vertice check examples/flange.json
python -m vertice build examples/flange.json --to stats,stl --budget 0
```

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

- `guide` mostra a sintaxe mínima. Consulte `guide shapes`, `guide mods`, `guide motion`, `guide rigs`, `guide studio` ou `guide output` quando necessário. `schema` emite o JSON Schema integral para validação de ferramentas.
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

## Esqueletos e expressões

![Quatro modelos articulados com a contagem de ossos de cada esqueleto](demo/Esqueletos.png)

O comando `template` gera uma cena JSON editável com malhas, esqueleto, pesos, câmera e um ciclo de dois segundos. Escolha o personagem pelo nome em inglês.

| Modelo | Ossos | Controles e movimento de exemplo |
|---|---:|---|
| `human` | 67 | Tronco, braços, pernas, mãos e dedos. A personagem acena e sorri. |
| `quadruped` | 44 | Quatro patas, jarretes, orelhas e cauda. O cachorro inclina a cabeça e abana o rabo. |
| `bird` | 36 | Asas em três segmentos, patas, dedos, cauda e bico. A ave bate as asas. |
| `face` | 20 | Pescoço, cabeça, olhos, pálpebras, sobrancelhas, bochechas, nariz, lábios, língua e mandíbula. O retrato pisca e sorri. |

```sh
vertice template human > pessoa.json
vertice build pessoa.json --to stats,blend,glb,html --budget 0
vertice template bird | vertice build - --to html,glb
vertice guide bones-quadruped
vertice guide rigs
```

Abra o HTML para girar a câmera, pausar a animação e alternar a exibição dos **Ossos**. O visualizador carrega Three.js pela internet. Para editar os ossos no Blender, abra o BLEND, selecione a armadura e entre em *Pose Mode*. No MCP, peça `guide` com `{"topic":"template-face"}` e passe a cena retornada como `patch` de `edit`. Em Python, use `from vertice.templates import template` e `api.build(template("bird"), formats=["glb"])` com `from vertice import api`.

### Mudar a expressão

No retrato, levante só a sobrancelha esquerda no quadro 13 e volte ao repouso no 25. As outras trilhas continuam tocando.

```sh
vertice template face > rosto.json
vertice edit rosto.json '{"objects":{"rig":{"pose":{"brow_L":{"keys":{"p":[[1,0,0,0],[13,0,0.025,0],[25,0,0,0]]}}}}}}'
vertice build rosto.json --to png,html,blend --frame 13
```

Cada entrada de `pose` recebe uma transformação fixa ou trilhas de `p`, `r`, `s` com `keys` e `ease`. As transformações são relativas ao repouso nos eixos locais do osso. O eixo Y local vai de `head` a `tail`. Os filhos acompanham o movimento do pai por cinemática direta. Os sufixos `_L` e `_R` indicam os lados da personagem, que olha para −Y e tem a esquerda em +X.

### Usar em outra malha

Crie um objeto como `"rig":{"type":"armature","preset":"human"}` em `objects`. Os três esqueletos de corpo incluem o rosto por padrão. Use `"face":false` para omitir os ossos faciais. Para alterar proporções ou criar uma hierarquia própria, defina `bones` por ID. Cada entrada acrescenta ou substitui um osso inteiro. Informe `head` e `tail` em metros no espaço da armadura e, se necessário, `parent`, `roll` em graus e `deform` (padrão `true`). Consulte `vertice guide bones-human` para ver todos os IDs e coordenadas.

Na forma ou instância, `skin.rig` define a armadura como pai. Posicione a peça em repouso no espaço dessa armadura e escolha um vínculo.

| Campo na peça | Efeito |
|---|---|
| `"skin":{"rig":"rig","bone":"head"}` | Toda a peça acompanha um osso, útil para óculos e acessórios. |
| `"skin":{"rig":"rig","auto":["upper_arm_L","forearm_L"]}` | Cada vértice combina os dois segmentos mais próximos, com pesos inversamente proporcionais à distância ao quadrado. Sem a lista, todos os ossos deformadores concorrem. |
| `"skin":{"rig":"rig","weights":[{"head":1},{"head":0.4,"jaw":0.6},{"jaw":1}]}` | Uma entrada por vértice original de `mesh`, na mesma ordem. Cada entrada aceita de um a quatro pesos positivos até 1. O motor normaliza a soma. |

Anime os ossos ou a armadura. A peça vinculada aceita transformação de repouso, sem trilhas próprias ou `spin`. Os modificadores de geometria, inclusive `mirror`, atuam antes da deformação. Cada instância escolhe seu próprio vínculo. Para regiões próximas entre si, como os lábios, prefira pesos explícitos ou restrinja a lista automática. O [exemplo de dois ossos](examples/armature.json) combina uma faixa flexível e uma esfera rígida.

O BLEND preserva a armadura editável. O GLB contém juntas, pesos e animação. OBJ e STL registram a geometria na pose do quadro solicitado. Um esqueleto sem malha pode ser aberto em BLEND ou visualizado no HTML. Os ossos são controles e ficam invisíveis nos renders. Os campos `armatures`, `bones` e `skinned_meshes` aparecem nas estatísticas de conjuntos com armadura. Cada armadura aceita até 256 ossos e 64 níveis de parentesco. Os ossos contam no limite de 2.048 elementos expandidos.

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
| `type` | `box`, `sphere`, `ico`, `cylinder`, `cone`, `plane`, `torus`, `extrude`, `lathe`, `tube`, `horn`, `mesh`, `group`, `armature`, `instance` ou `particles` |
| `p`, `r`, `s` | posição XYZ, rotação Euler XYZ e escala positiva (vetor ou escalar), locais ao `parent` |
| `mat` | cor direta ou ID em `mats`. O material aceita `color`, `metal`, `rough`, `emit`, `pattern` (`noise`, `bands`, `dots` ou `cracks`), `second`, `frequency`, `bump` e `jitter` |
| `role` | `model` por padrão. `stage` participa do render e do BLEND. `tool` é um operando booleano invisível no render. Ambos ficam fora das exportações de geometria |
| `mods` | sequência ordenada de `bevel`, `shell`, `subdiv`, `array`, `mirror`, `displace` (relevo de ruído com `strength` e `scale`), `union`, `intersect` ou `subtract`. Operações booleanas referenciam `with_id` |
| `repeat` | inclui a peça original nas `n` cópias, com `step` XYZ ou `arc` em graus em torno de Z do pai. No arco, a cópia i gira i × arc / n |
| `instance` | `of` referencia uma forma existente, compartilha a malha e copia os modificadores. Pode ter material e transformação próprios |
| `keys` | trilhas de `p`, `r` ou `s`. Cada chave é `[quadro,x,y,z]`. `ease` aceita `linear`, `smooth`, `step`, os presets `back`, `out-back`, `in-back` ou uma curva CSS `[x1,y1,x2,y2]` (x entre 0 e 1; y fora de 0–1 gera antecipação e overshoot) |
| `spin` | soma uma rotação XYZ até o quadro `frames+1` para fechar um ciclo. Use um grupo pai para animar conjuntos repetidos |
| `particles` | pontos 3D instanciados com `n`, `spread`, `velocity`, `gravity` em Z, `radius` e `life` em quadros. A raiz `seed` controla a distribuição |

`horn` é um tubo afunilado ao longo de um arco: `radius` na base, `top` na ponta, `length`, `curve` em graus (dobra para +X local), `segments` e `rings`. Serve para chifres, chamas, caudas e pontas de chapéu dobradas.

`lathe.profile` recebe pares [raio, altura] ordenados de baixo para cima. Passe pelo eixo nas pontas para formar tampas ou use `closed:true` para fechar um perfil anular. `extrude.points` define um polígono simples XY centralizado em Z. `tube.points` recebe posições 3D e aceita `curved` e `closed`. O fechamento é implícito, sem repetir o primeiro ponto. Em `mesh`, cada face referencia índices a partir de zero, em ordem anti-horária vista do exterior.

`lowpoly:true` deixa as faces chapadas e aplica `jitter` 0,12 por padrão: cada face recebe um tom levemente diferente, gravado como cor de vértice e exportado no GLB (`COLOR_0`). `jitter` no material ajusta ou desliga (0). Padrões `dots` (pintas) e `cracks` (rachaduras) usam `second` como cor das pintas ou linhas. Com `texture` (128 a 1024) em qualquer forma com padrão, a cor é assada numa textura do GLB.

`style:"toon"` troca o sombreamento realista por faixas chapadas de cel shading, iluminadas pela primeira luz, com as cores hex exatas e fundo na cor de `world`. `outline` (0 a 10) desenha um contorno de tinta por casco invertido, com largura constante na tela (proporcional à distância da câmera) nos renders (PNG, MP4, prévia e BLEND). O contorno nunca entra nas estatísticas nem nas exportações de geometria.

O tempo vai de 1 a `frames` (48 por padrão), a `fps` quadros/s (24 por padrão). A câmera aceita posição, `look` como vetor ou ID rastreado, `lens` em mm, `ortho`, `fstop` e `path`. Luzes podem ser `area`, `point` ou `sun`. A cena já inclui iluminação de estúdio se `lights` for omitido. `fx.glow` é o limiar de brilho, `fx.mist` controla névoa por profundidade e `fx.blur` é a abertura temporal em quadros.

## Formatos e limites

- `stats` mede vértices, triângulos, limites XYZ globais e faces degeneradas após modificadores. `boundary_edges` conta arestas com uma face. `nonmanifold_edges` conta arestas com quantidade de faces diferente de dois, incluindo as abertas. É um diagnóstico topológico parcial. Autointerseções, orientação e tolerâncias de fabricação exigem verificação específica.
- `blend` guarda a cena nativa com câmera, luzes, materiais, modificadores e efeitos. `png` grava o quadro escolhido, com alfa opcional. `mp4` grava H.264 sem áudio e sem transparência.
- `glb` reúne as transformações em um clipe, inclui a pose de fechamento e usa materiais PBR. Para preservar um padrão de cor, defina `texture` como 128, 256, 512 ou 1024 na forma. Sem `texture`, o padrão vira a cor base. Relevo procedural, iluminação do estúdio, névoa e brilho de composição permanecem no BLEND e nos renders. Mantenha operandos booleanos fixos em relação à peça ao animar, pois a malha no GLB é estática.
- `preview` grava `preview.png` (512 × 512) com quatro vistas automáticas do modelo inteiro: frente, três quartos, lado e de cima. A câmera se enquadra sozinha pelos limites da geometria. É a verificação visual mais barata para um agente: uma imagem pequena no lugar de vários renders. Custa 4 × 256² × até 8 amostras.
- `html` grava `scene.html`: uma página Three.js autônoma com o GLB embutido em base64, controles de órbita e a animação tocando. Com `style:"toon"` usa `MeshToonMaterial` e com `outline` usa `OutlineEffect`. Carrega o three.js 0.170 do jsDelivr.
- `obj` inclui `scene.mtl` na mesma pasta. `stl` é binário e não registra a unidade física. Ambos exportam o quadro escolhido.
- São aceitos até 2 MB por JSON, 1.024 objetos declarados, 2.048 após expansão, 3 milhões de triângulos estimados e 3.600 quadros. O custo dos modificadores é aproximado. A contagem real do modelo é conferida após a avaliação. A cena é reconstruída em um processo com scripts automáticos desativados e sem código fornecido pelo agente.

Esta versão trabalha com o subconjunto declarado no esquema. Não inclui importação de cenas externas, escultura ou simulação de fluidos.

## Reproduzir os exemplos

```sh
vertice build examples/atlas.json --to stats,glb,blend,png --quality final
vertice edit video.json @examples/atlas.json --rev new
vertice edit video.json @examples/video.patch.json
vertice build video.json --to mp4 --quality standard --timeout 1000
vertice build examples/flange.json --to stats,stl,obj --budget 0
vertice build examples/armature.json --to stats,blend,glb,html --frame 25
python -m unittest discover -s tests -v
```

O planetário tem 35 declarações, 72 quadros e duas texturas opcionais. A peça de cinco furos demonstra ferramentas booleanas e matrizes. A suíte inclui testes do contrato, edição concorrente, validação dos arquivos e uma sessão MCP por stdio. Testes de integração indicam quando uma dependência não está disponível.

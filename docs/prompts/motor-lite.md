# Prompt para o Claude Code: motor `lite` (Vértice 3D sem Blender)

Cole o texto abaixo no Claude Code, na pasta do repositório `Gabsherex/vertice3d`.

---

Implemente no Vértice 3D um segundo motor, `lite`, que execute a mesma cena JSON sem o Blender. Ao terminar, abra um PR no GitHub.

## Contexto
- Antes de começar, leia `AGENTS.md`, `README.md`, `vertice/model.py` (esquema da cena), `vertice/contract.py`, `vertice/api.py` (`runtime`, `build`, cache e orçamento), `vertice/engine.py` e `vertice/geometry.py` (o que roda dentro do Blender) e `vertice/sculpt.py`.
- Parta da branch `ref-imagem` ou de `main`, se o PR #4 já tiver sido mesclado. Crie a branch `motor-lite`.
- O motor `blender` atual continua existindo e não pode quebrar.

## O que fazer
1. **Seleção do motor:** adicione `--engine lite|blender|auto` à CLI (`check` e `build`), à API e ao MCP. Com `auto` (padrão), use `blender` se ele estiver disponível na ordem atual de `runtime()`. Caso contrário, use `lite`. A resposta JSON informa o motor usado.
2. **Geometria (`vertice/lite/geometry.py`):** escreva em numpy todos os tipos do esquema, incluindo `box`, `sphere`, `ico`, `cylinder`, `cone`, `plane`, `torus`, `lathe`, `extrude`, `tube`, `horn`, `mesh`, `group`, `instance`, `repeat` e `particles`. Mantenha os mesmos eixos (Z para cima), unidades, ordem de transformações (`p`, `r` em graus Euler XYZ, `s`) e hierarquia (`parent`) do motor Blender. Reaproveite `geometry.py` onde ele não depende de `bpy`.
3. **Modificadores na ordem declarada:** `mirror` e `array` direto. `subdiv` com Catmull-Clark. `displace` com ruído 3D determinístico pela `seed` da cena. `shell` por deslocamento ao longo da normal, com faces laterais. `bevel` simplificado, chanfrando arestas acima de `angle`. `union`, `subtract` e `intersect` com `manifold3d`.
4. **Animação:** avalie `keys`, `ease` (todos os presets e `cubic-bezier`) e `spin` por quadro, como no motor Blender.
5. **Saídas:**
   - `stats`: vértices, triângulos, bounds, `degenerate`, `boundary_edges`, `nonmanifold_edges`, com os mesmos nomes de campo.
   - `glb`: PBR, cores de vértice do `jitter` e animação das transformações em keyframes glTF.
   - `obj` com `.mtl` e `stl` binário.
   - `html`: reaproveite o gerador atual (Three.js com toon e contorno).
   - `png` e `preview` (4 vistas, 512×512): renderize a página `html` com Playwright e Chromium headless, com o laço de desenho parado e só os quadros necessários. Respeite `style: "toon"`, `outline`, `world`, câmera e luzes. Sem Playwright, use um rasterizador simples em numpy para o `preview`.
   - `mp4`: quadros do Three.js codificados com ffmpeg (H.264, `-preset veryfast`).
   - `blend`: só existe no motor `blender`. No `lite`, devolva um erro claro.
6. **Orçamento e cache:** inclua o motor na chave do cache. Mantenha a fórmula de `mp_samples` e o `--budget`.
7. **Dependências:** crie o extra `lite = ["numpy", "manifold3d", "trimesh", "playwright"]` em `pyproject.toml`. O núcleo continua só com pydantic.

## Qualidade e testes
- Crie `tests/test_lite.py`. Para `examples/flange.json`, `examples/atlas.json`, `examples/refs/bird.json` e `examples/refs/girl.json`, compare `stats` entre `lite` e `blender` quando o Blender existir (tolerância de 2% em vértices e triângulos e 1e-3 nos bounds). Sem Blender, compare com valores de referência gravados.
- Teste booleanas (a flange precisa sair com 5 furos), `subdiv`, `ease` com overshoot e GLB animado, validado com `trimesh` ou `pygltflib`.
- Gere `preview` dos 4 exemplos pelo `lite` e confira visualmente se os personagens aparecem inteiros, com contorno e cores corretas.
- Rode `python -m unittest discover -s tests -v`. Tudo precisa passar.

## Documentação
- No README, crie a seção "Motor lite (sem Blender)" com instalação (`pip install '.[lite]'` e `playwright install chromium`), o que cada motor suporta (tabela) e o que só o Blender faz (`.blend` e render realista do Cycles).
- Atualize `AGENTS.md` e `vertice/guide.py` (`guide output`) com o `--engine`.
- Escreva a documentação em português, no estilo atual do README.

## Entrega
- Faça commits pequenos e claros, em português.
- Faça push da branch `motor-lite` e abra o PR para `main` com o resumo das mudanças, a tabela de suporte, os resultados dos testes e as imagens de preview geradas pelo `lite`.

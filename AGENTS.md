# Instruções do Codex para o Vértice 3D

## Modelagem obrigatória de personagens

- Sempre modele personagens em 3D com malhas poligonais próprias. Construa a silhueta, os volumes e os traços característicos editando vértices, arestas e faces. A regra vale também para mascotes e personagens estilizados ou low-poly.
- Nunca entregue um personagem montado apenas com esferas, cilindros, cubos ou outras primitivas. Primitivas podem servir de base para modelagem ou de detalhes auxiliares. Apenas mover, girar, redimensionar, juntar, suavizar ou subdividir primitivas é insuficiente.
- No JSON do Vértice, use `"type": "mesh"` com `vertices` em XYZ e `faces` com índices a partir de zero, em ordem anti-horária vista de fora. Em scripts do Blender, crie ou edite a geometria com `bpy` ou `bmesh`. Modele os contornos e as articulações de acordo com o desenho do personagem.
- `vertice ref` (silhueta de frente + perfil) só fornece a base e as medidas. A malha que ele gera nunca é a entrega. Use `reference.measure` e `reference.sample` para tirar proporções e cores do desenho. Modele as partes com `vertice/sculpt.py` (`loft`, `sweep`, `ellipsoid`, `shell`, `mirror_x`): corpo, cabeça, olhos, boca, cabelo, membros, roupas e acessórios. Veja `examples/refs/bird.py` e `examples/refs/girl.py`.
- Antes da entrega, inspecione a malha e a silhueta de frente e de perfil. Confira `stats` e `preview` no Vértice. Em animações, confira também os quadros intermediários para detectar deformações, membros soltos ou partes que desaparecem.

## Como usar o Blender no Codex

1. Na raiz do projeto, com as dependências instaladas, confira o motor selecionado com `python -c 'from vertice.api import runtime; print(*runtime())'`. Respeite a ordem de `vertice/api.py` — `BLENDER`, `VERTICE_PYTHON` com `bpy`, `blender` no `PATH` e Python atual com `bpy`.
2. No Debian 13, o caminho testado é `/usr/bin/blender` (4.3.2). Se o arquivo for executável e não houver motor configurado, use `export BLENDER=/usr/bin/blender`. Em outro ambiente, localize o executável com `command -v blender`. Confira a versão com `"$BLENDER" --version` se definiu a variável.
3. Se faltar o motor, siga o [passo a passo de instalação no README](README.md#blender-no-codex). Em ambientes sem acesso administrativo, use a alternativa com Python 3.11 e `bpy` descrita ali.
4. Teste a integração com `python -m vertice build examples/flange.json --to stats,stl --budget 0`. Verifique `ok`, `blender` e `files.stl` no JSON. O comando `check` sozinho só valida a cena.
5. Trabalhe em segundo plano. Para executar um script Python do projeto, substitua o caminho pelo arquivo real em `"${BLENDER:-blender}" -b --factory-startup -t 2 --python-exit-code 1 --python caminho/do/script.py`. Esse comando requer o executável. Para o motor `bpy`, use a CLI do Vértice.

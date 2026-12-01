# OmniFabric: what's worth taking

[humansensinglab/OmniFabric](https://github.com/humansensinglab/OmniFabric) (code Apache-2.0; paper
[arXiv 2609.30234](https://arxiv.org/abs/2609.30234), SIGGRAPH Asia 2026, CMU, UW, Texas A&M and Google)
turns one photo of a garment into a texture laid out on the garment's sewing pattern, ready to simulate.
Read on 2026-12-01: the paper's abstract and first ~40% verbatim (the rest only summarised), the
project page, the README, and the structure of four source files. Nothing was run.

## What it does

1. ChatGarment predicts a sewing pattern from the photo; it's simulated into a mesh.
2. An image model (Gemini, by hand in the Gemini app, or FLUX.2) repaints a grey frontal render of that
   mesh with the photo's garment, in the mesh's own pose.
3. A video model orbits that view; front, back, left and right frames are projected onto the mesh
   (Hunyuan3D-2's renderer) and baked into the pattern's UV space: a coarse texture with seams, gaps and
   baked-in shading.
4. Their trained LoRA on FLUX.1 cleans that up in UV space, conditioned on the frontal view and a
   **position map** (each texel's 3D position), then the panels are healed and padded.

## Verdict on the code and claims

Small and tidy: about 40 Python files, docstrings that say what each step writes, and a README that
is unusually honest about licences. Four commits; the inference code landed in one drop on
2026-11-02. The headline numbers (LPIPS 0.092 against 0.223 for Hunyuan3D-2.0) are on the authors' own
synthetic test set. Real photos are judged only by a 13-person study on 10 images. The output is a
colour map only: roughness, metal and normals stay at a default fabric preset, and the paper itself
says the map is "not intrinsic albedo".

**The pipeline itself is not usable for Agent Orange's users.** It needs Ubuntu, a 48 GB GPU and about
200 GB of models, and its parts carry licences that rule out commercial games: FLUX.1-dev and
FLUX.2-dev are non-commercial, the MiniMax-H3 licence excludes the EU, the UK, South Korea and the USA,
and Hunyuan3D-2 and Llama 2 (inside ChatGarment) have their own terms. So ideas only.

## Ideas, in the order I'd build them

1. **A check for lighting baked into colour maps** (`check_asset`, every project type). The paper's
   whole premise is that generated textures bake shadows and highlights in, and `blender-pbr-materials`
   already says base colour must carry no lighting, but nothing checks it. Bake the model's ambient
   occlusion to its UVs and compare it with the base colour's brightness. A strong match means shadows
   are painted in. It would catch image-model textures, phone-photo textures and hand-painted ones.
2. **Project reference views onto a model** (a `blender-texturing` script). `3d-asset-image-prep`
   already makes matching front, side and back views; nothing puts them on the model. OmniFabric's
   steps 3 to 4 show the recipe without any of its models:
   - Fit each view to the mesh's silhouette from the same orthographic camera before projecting
     (`coarse/project_multiview.py` scales each view to the silhouette's bounding box).
   - Weight each texel by how squarely it faces the view, and let the person's own views outrank
     generated ones (they weight input views 90 against 0.01 for generated ones).
   - Bake to UV, then heal and pad as in idea 4.
   - Then run idea 1's check, since projected photos carry their lighting.
   The cleanup their model does can't ship, so the result is a starting texture, labelled as such.
3. **Position maps for agents' review sheets** (`blender-asset-qa`). A UV layout coloured by each
   texel's 3D position (`sewing/position_map.py`) shows at a glance which island is which part of the
   model, and where a seam's two sides are. Agents misread bare UV layouts; this is cheap to render.
4. **Heal island borders before padding** (`blender-texture-baking`). Texels at an island's edge that
   came out semi-transparent or blended with the background show as faint, washed-out seams once the
   island is padded outward. `normalize/dilate_uv_panels.py` makes the border solid first, then pads.
   It applies to any texture assembled outside a bake: projected views, image-model output, composites.
5. **Real sewing patterns from GarmentCode** (to try before any skill). OmniFabric's patterns come from
   [GarmentCode](https://github.com/maria-korosteleva/GarmentCode) (MIT, pip package `pygarment`):
   parametric patterns for shirts, skirts, trousers and dresses. `blender-clothing` today offsets the
   body, and the skill itself warns that this isn't a flat pattern. Real panels could feed Marvelous
   Designer or Blender cloth. Unverified: which formats it exports and whether Marvelous Designer imports
   them cleanly.

Not taken: ChatGarment (photo to pattern; a Llama 2 model), the video-model orbit, and the LoRA.

---
name: blender-hair-shapes
description: Realistic strand hair in Blender 5.3 built from shapes. Measure the references with cameras fitted to them, make a hair cap that all hair grows from, block the hairstyle out as locks (curves with a radius, or creased mesh strips), match the blockout to the references in millimetres, then convert it to strand hair with Geometry Nodes. It stays editable by hand, and bakes to brushable curves and Alembic grooms for game engines. The locks become the clumps; tapered tips, stray hairs and baby hair are added on top. Use for any styled hair from references: bangs, parts, pigtails, braids, buns, ponytails.
license: GPL-3.0-or-later
---

# Hair from shapes

Combing guide hairs by script makes helmets: one even sheet, no clumps, cut-off tips. Here you
shape the hair instead, the way stylised hair is modelled. Every big shape of the hairstyle becomes a
fat tube:
- a chunk of the bangs;
- a section of the side hair;
- a piece of the crown;
- a plait of a braid.

Each tube is a curve from root to tip, with a radius at each point. Together the tubes are the
hairstyle's volume and silhouette.

Geometry Nodes then lays guide hairs along each tube's surface and fills it with strands, and
clumping breaks each big shape into the small clumps inside it. Thin tubes, one per little clump,
are the commonest mistake: they leave gaps, cross through each other and read as spaghetti.

`scripts/hair_shapes.py` does the conversion and the detail. Import it into your own Blender script:
```python
import sys; sys.path.insert(0, r"<this skill>/scripts"); import hair_shapes as hs
```
`scripts/hair_match.py` (imported by it) fits cameras to the references and measures against them.
`blender -b -P hair_shapes.py -- --selftest <dir>` builds a test head (bangs, side locks, a pigtail
into a braid, a mesh strip), converts it and renders before and after. Run it once if you change the script.

**The shapes from code, in order.** Each call does one job and returns what it made. The details are in section 4.
```python
S = hs.shapes                                       # shape_tools.py; its docstrings give every argument
S.projects(); S.use("bangs-hime")                   # an existing scene: see its projects, pick one
S.project(head, "hair")                             # or a new project on this head
ref, fit = S.fit_reference(mesh, src_pts, head_pts)   # a hidden copy of the sculpt fitted to the head by 3+ point pairs
info = S.flow_group(ref, "Bangs", box=(lo, hi))     # a first blockout of one section, straight off the sculpt
pts = S.reference_path(ref, rays)                   # or trace one stroke yourself, root first
with S.batch():                                     # many curves at once: saved once, at the end
    g = S.group("Side L")
    cs = [S.curve(g, pts) for pts in strokes]
    S.walls(cs)
old = S.revise({cs[0]: new_pts})                    # a stroke drawn again in place (section 4); then convert()
S.through_head(["Side L"])                          # no curve or wall through the head (an ear): section 7
S.convert(["Side L"])                               # after the batch, never inside it
S.strands(["Side L"], material=mat, parent=head, cap=cap)
```

## 1. Measure the references
Don't eyeball the references; measure them. Eyeballed hair comes out with bangs at the wrong height,
a crown too wide and braids too long, and in the wrong colour.

When the references are drawn or rendered on the head you're given, fit a camera to each view:
```python
cam = hs.ref_camera(r"refs/hair_front.png", head, az=0, out="fit_front.png")   # az: 0 front, 90 her left, 180 back
cam45 = hs.ref_camera(r"refs/hair_left_45.png", head, az=45, search=10)        # "45" views are often 40-50
print(hs.measure(cam))
```
- Horns, or anything else modelled apart from the head that shows in the references, go in with
  `extras=[horns]`. They count as part of the bare head when the camera is fitted.
- Generated references drift: the head comes out a little moved or reshaped from view to view.
  - Each view gets its own camera fit, so that's allowed for.
  - A misfit of 10–20% means the picture's head isn't quite this head. Trust the 3D head over
    the picture, and the picture for the hair.
- `ref_camera` finds the framing from the bare head, so the hair is left to compare. Check its
  printed misfit (a few % is good) and its `out` picture: the head's outline in green should sit on the
  reference's face and shoulders.
- `measure` gives the reference's hair in metres: the top of the hair, its outer edges every 2 cm down,
  the bang line and hairline (where hair first ends on skin), and the lowest points (braid ends).
  Write them into your plan. They're the targets for the locks' ends and widths.
- The default finds dark hair, greys and blue-to-purple dye. For other hair, pass `hair_colors=` with a
  few colours picked from the reference (highlight, mid, shadow).
- Without references on this head, set the cameras up by hand and compare side by side, but still
  measure what you can: bang line against the eyes or brows, length against the chin and shoulders.
- Look as well as measure, with Blender's window open (its MCP if you have it), not only headless.
  - Put each reference on its fitted camera as a background image, in front and half see-through:
    `cam.data.background_images`, with `display_depth = 'FRONT'` and `alpha` about 0.5.
  - Look through that camera in the viewport, and take screenshots of the hair over the reference.
  - Do this before each change and after it, for the finished hair as well as the tubes.
  - Numbers and side-by-side renders miss whole shapes. A side lock hanging over the cheek instead of
    just in front of the ear, or one wide sheet where the reference has a few thin locks, is plain
    when the two lie on top of each other.
- **By hand: Reference Views** (the top of the Hair tab) when the pictures were made from fixed cameras
  round this head, e.g. square renders of the bald head given to an image generator that keeps the framing.
  - The cameras it makes: Lens 85 mm on a 36 mm sensor, level with the head's centre and aimed at it, far
    enough back that 0.56 m across fills the picture there. The centre is half way across the skull from
    front to back, 17 cm under the top of the head. The angles go round her left: front 0, 45, left 90,
    back 180, right -90.
  - **Load Reference Views**: pick the pictures together in the file browser. Their names say the view
    (front, back, left, right, 45 or a three-quarter, or degrees). In a saved file, with Blender's preference
    Default Relative Paths on, a newly loaded picture's path is relative to the .blend (`//front.png`), as Blender's
    own Open Image does (1.2.162). Unsaved, on another drive, packed or linked, it stays as it is; a picture already
    in the file keeps its own path.
  - Each picture goes on its own camera, placed where it was taken. **Look Through** one (the list under the
    button) to see the picture over the view; it turns the viewport overlays on, since the picture is one.
  - Opacity and Picture in Front set how it shows. Lens and Frame move every camera, for pictures made
    another way.

## 2. Make the hair cap first
Three rules hold for every hairstyle:
1. **There's always a hair cap.** It's the scalp inside the hairline, as its own mesh. **It's never
   rendered**, in Blender or in any engine: only the curves go to an engine, and the head's skin
   shows wherever they don't cover. So the cap hides nothing. The strands must cover the scalp
   themselves, and you judge coverage with the cap hidden, from every side and from above. A cap
   coloured like the hair hid a balding groom once; the person saw straight through it.
2. **Hair grows only from the cap.** Every strand's root is on it.
3. **No hair goes through the model.**

**Best: a cap made for a real hairline.** A MetaHuman groom comes with its scalp (`SKM_MH_Groom_Scalp`) and
the head it was made for. The person supplies them (don't ship Epic's meshes). Append both, then:
```python
cap, info = hs.fit_cap(scalp, head, from_head=mh_head)   # lines mh_head up with head (ICP), moves the scalp
                                                          # the same way, subdivides it, shrinkwraps it 0.3 mm out
```
- `info` gives the fit: a mean of 2–3 mm and a scale near 1 is good. Over 5 mm, the heads differ too much:
  place the scalp by hand and call `fit_cap(scalp, head)` without `from_head`.
- Keep `subdivide` (2): a MetaHuman scalp has 1,760 faces, and unsubdivided its faces cut through the
  head between their corners, so skin pokes through in dots.
- By hand: select the head the scalp came from, then the scalp (active), and click **Fit Hair Cap** (the
  shrinkwrap icon next to Hair cap).

**Without one,** find a hairline from the head:
```python
hairline = hs.hairline(head)        # found from the head: the ears, then a human hairline round them
cap = hs.hair_cap(head, hairline)
```
- **The hairline, found:** `hs.hairline(head)` finds the ears, as thin flaps sticking out of the sides,
  and builds the line the way hair grows:
  - the forehead;
  - temples a little higher;
  - a sideburn down in front of each ear;
  - over each ear just above where it joins the head;
  - down behind it to the lobe;
  - the nape below.
- **Adjusting it:** use `front`, `sideburn` and `nape` against the references, or edit the points.
  Too high around the ears leaves roots with nowhere to grow.
- **Where the found cap comes from:** it's the head's surface on the crown side of the hairline,
  reached from the top of the head, so ear tips stay bare. It sits 0.3 mm over the head and keeps the
  head's UVs.
- **Getting the hairline right:** take it from the references: where `measure` puts the hairline,
  and the temples and nape in the side and back views. To compare, show the cap in a debug colour
  for a moment (it's a wire and never rendered), then hide it again.
- **It stays in Blender:** only the curves go to the engine. The cap is where they grow from, what
  the brushes and `follow` attach to, and where the roots' UVs come from: it keeps its UVs. It's a wire
  in the viewport, so the viewport shows the skin an engine would.
- **Hair made before the cap:** `hs.use_cap(cap, head)` roots it on the cap. By hand, **+** (Make Hair Cap)
  or **Fit Hair Cap** next to Hair cap in the panel does all of it, the hair already there included.

Then the rules carry through every step:
- `hs.braid(..., root=cap)`: each braid strand starts on the cap, under the gathered hair, and the tail
  locks run inside the braid from there.
- `hs.to_cap(cap, "Section")` after the blockout: any lock whose root is off the cap gets a root on it.
  It prints the ones it had to join from far away; route those by hand, under other hair.
- `hs.hair(..., parent=head, cap=cap)` and `hs.strays(..., cap=cap)`: a live "Keep Out Of Head" modifier
  puts every root on the cap. It also pushes back out any point that frizz, noise or clumping took
  into the head. `hs.baby_hair(..., cap=cap)` grows only on the cap.
  - From 1.2.81, Keep Out Of Head checks the distance from the nearest face hit to the open
    edges themselves. Hair hanging past a cut bust can look fine in a report yet bend sharply
    onto the rim in an older modifier. Inspect it from below. That check lets a point be only
    when its nearest point of the mesh is within 2 mm of the open edge. It was not enough: see
    the next two notes.
  - **Hair that passes an open edge is beside the head, not in it: `report`** (1.2.122). A bust
    is cut open under the shoulders, a head at the neck. Past such an edge a point can lie far
    behind the faces at the edge with no skin gone through to get there. Up to 1.2.121 `inside`
    judged each point by its nearest face alone, and passed one behind it only when the nearest
    point of the mesh lay within 2 mm of the open edge. Where the skin flares out towards the
    cut, as a shoulder does, a point under the cut has its nearest point further in.
    - Observed on hair15 (1.2.119): `inside` 1 of 350,215 strands, 35.4 mm deep. It was the end
      of a pigtail that curls in under the place where the shoulder is cut off. Its last point's
      nearest point of the head lay between 2 and 3 mm in from the open edge. No segment of the
      strand crosses a face, and nothing done to the hair could bring `inside` to 0.
    - The rule now, on a mesh that has an open edge. A point further behind its nearest face
      than 0.5 mm is deep. Each straight step of a strand, from one point to the next, is looked
      at for the last face it goes through: through a face's front the strand comes in, through
      its back it goes out. A deep point is inside when the strand has come in more often than
      it has gone out, or came in through the last face it met. A deep root counts as having
      come in, unless its nearest point of the mesh is within 2 mm of an open edge. A strand
      that gets behind the faces round an open edge went through no face. Its points there are
      not inside, however deep they are and wherever their nearest point of the mesh lies: on
      the edge or in from it.
    - A mesh with no open edge is judged as before, each point by its nearest face. There is
      nothing to go round.
    - Still counted, as deep as before: a strand through the skull, a strand that dips more than
      0.5 mm under the skin, a strand under the skin from its root on. A deep point within 2 mm
      of an open edge is still not measured, and neither is the root.
    - A strand that goes in through the skin and runs on down past the cut has not come out. Its
      end under the cut counts with the rest.
    - The same rule holds for every mesh in `avoid`.
    - `inside` 0 no longer tells you that no hair hangs where the body would be under a cut
      bust. Hair that turns in under the cut went through no skin. See "A cut bust needs a body
      under it" in section 3.
    - Tested on made-up meshes (`tests/inside.py`). A cone that flares out to an open edge, with
      a strand hanging past the edge whose last points have their nearest point of the mesh on
      the edge, 3 mm and 8 mm in from it, 5 to 15 mm behind the faces: not inside (1.2.121: 1,
      15 mm deep). The same on up into the hollow through the opening: not inside. The strand
      pushed in through the wall above the edge: inside, 15 mm. A 2 mm dip under the wall before
      the edge: inside, 2 mm, and its end past the edge not measured. A root 3 mm under the
      wall: inside, 3 mm. A strand that begins under the cut: not inside. The cone with a ball
      through its wall, two shells in one mesh: a strand in through the ball and on under the
      cone's wall is inside, 9 mm; one that reaches the same place round the open edge is not.
      A closed ball, turned and moved as an object: seven strands, each counted or not, and as
      deep, as 1.2.121 did. The same ball with one face taken out, far from the hair, judged by
      the rule for open meshes: the same seven answers.
    - Tried on hair15's head mesh (23,860 triangles, 604 open edges) and that strand, both
      rebuilt from saved points in background Blender: 1.2.121 counts it, 1.2.122 does not. A
      copy moved 50 mm towards the neck goes in through the shoulder's skin between its points
      29 and 30: counted, 37.1 mm deep, as 1.2.121 gave. A copy with only its hanging part
      moved 40 mm that way crosses no face: not counted (1.2.121: 37.7 mm).
    - It is no slower. 5,000 copies of that strand, each within 3 mm of it: 1.1 s where 1.2.121
      took 2.4 s. 5,000 strands of 30 points clear of the head: 0.76 s where it took 0.79 s.
      Only a strand with a point behind its nearest face gets rays, and of its steps only those
      with a face near enough to meet.
    - Run in the scene since, on 1.2.123 (reported from the scene, not run here). First
      `hs.update_keep_out()` changed all 68 hair objects. Then `hs.report(all 68, head, cap=cap,
      render_density=True)` read 350,647 strands in 155 s: `inside` 0, `off_cap` 0, `backwards` 0.
      1.2.119 counted 1 inside, the strand above. Not run: a render.
  - **The same for Keep Out Of Head** (1.2.123, group version 5). Up to group version 4 the
    modifier set a point on the skin when it lay behind its nearest face, within Reach (30 mm)
    and not within 2 mm of an open edge. A strand end under a bust's cut whose nearest point of
    the mesh lay further in was thrown up onto the shoulder. On the made-up cone the last two
    points of the strand were moved 10.4 and 15.4 mm onto the skin. (On hair15 this was not
    seen: the strand end above was 35.7 mm from the skin, out of Reach.)
    - From group version 5, on a mesh that has an open edge, a point deeper than Margin is
      moved only when the strand got there through the skin, by the rule `report` uses, with
      Margin for the 0.5 mm. Points within Margin of the skin are lifted as before. On a mesh
      with no open edge nothing changed.
    - **A file that still has the older group must be updated.** Hair grown before 1.2.123
      keeps the group it was grown with. Run `hs.update_keep_out(hair_objects)`. It gives the
      modifiers the new group, keeps their Head, Cap, Avoid, Margin and Reach, and returns how
      many it changed. The old group stays in the file for modifiers not yet updated: under its own
      name from 1.2.166, as "AO Keep Out Of Head (v4)" in files changed by 1.2.123–1.2.165 (see
      "Older grooms keep their node groups" in the Gotchas). Hair grown from 1.2.123 on gets version 5.
    - What `report` counts, the modifier moves when the point is within Reach and mostly behind
      its nearest face. What the modifier leaves because it is past an open edge, `report` does
      not count. They still differ here:
      - The modifier reaches 30 mm. `report` counts a deep point at any distance from the skin.
      - The modifier leaves a point that is off to the side of its nearest face (its distance
        more than twice its depth). `report` has no such test.
      - The modifier lifts points within Margin of the skin. `report` does not count them.
      - `report` does not measure the root. The modifier sets it on the cap.
      - `report` measures from the flat faces, the modifier along the mesh's shading normals.
    - Tested on the same made-up meshes: for every strand the modifier moved the points the
      test's own copy of the rule names and no other, each to 0.5 mm over the skin. A point
      40 mm deep that went in through the wall is counted by `report` and left by the modifier.
      `tests/rest.py`: a line that turns in under a cut bust and up into its hollow is left
      (group version 4 moved its end); a line through the shoulder's skin is moved.
    - Tried on hair15's head mesh with that strand: only the root is moved. 50,000 copies of
      it, each within 3 cm of it (1.9 million points): group 4 moved 80,864 points, group 5
      64,257 and none that 4 did not. It took 7.4 s where group 4 took 6.7 s, and with a mesh
      in Avoid 16.5 s where group 4 took 16.2 s. (Another Blender was running, and the same
      group's time changed by a second from run to run.)
    - Run in the scene since, on 1.2.123 (reported from the scene, not run here):
      `hs.update_keep_out()` changed all 68 hair objects. `report` then counted 0 inside of
      350,647 strands at render density (see the note above). Not run: a render.
  - **Check the first few points after the roots along a part** (1.2.104). An imported head
    can have separate rows of vertices at exactly the same positions along a seam. Older
    versions treated both rows as open edges. Strands could dip through the scalp there
    and the report could miss them. Keep Out Of Head (group version 4), the reference
    tools and the report now distinguish these seams from real openings. The original
    mesh stays untouched. For existing hair, run `hs.update_keep_out(hair_objects)` to
    update just those modifiers in place, keeping their Head, Cap, Avoid, Margin and Reach.
    Then run `hs.report(hair_objects, head, cap=cap, render_density=True)` on a saved copy.
- `hs.report(hair, head, cap=cap)`: `inside` (strands that go into the head: through its skin, or
  under it from the root on) and `off_cap` (roots off the cap) must both be 0.
- **Anything else on the head** (horns, a crown, a helmet) is an obstacle too:
  - Put it in a collection with `avoid = hs.avoid_collection([horns])`.
  - Pass `avoid=avoid` to `hair`, `strays`, `baby_hair` and `report`.
  - The keep-out step then keeps hair out of it, and `inside` counts it.
  - Part the locks round it in the blockout: hair that has to be pushed out of a horn flattens
    against it.

## 3. Read the references, then plan the sections
Agents read references badly. They place hair where it looks about right, then call it good enough.
Read them as a hairdresser would, and write down what you read before building anything.

**Where a section starts is where its hair leaves the scalp, not where it comes into view.**
- Roots are hidden under the hair. A face-framing lock that you first see at eye level doesn't start
  there: follow it up along its flow to where it parts from the scalp.
  - Side locks usually start at the front hairline, at or behind the bangs' outer corners, high on
    the head, and fall past the eyes.
- Follow every section up to its roots in the views that show the top of the head: the back, the
  45s, any view from above, a 3D reference.

**Read where each section sits relative to everything on the head** (ears, horns, a crown, a hat,
ornaments):
- Ask in every view: does it pass in front of the thing, behind it, beside it, over it, round it?
  And do its roots start before or after it along the part?
- Build only what the views show. If the hair separates behind a horn, it starts behind the horn.
  Don't route hair round an obstacle unless a view shows the hair going round it.

**With a 3D hair reference** (a mesh of the hairstyle), it's the authority on construction:
- **Fit Reference** (1.2.67) lines up a sculpted bust of another size or orientation. Set Head and
  Reference in the Hair tab. Click a landmark on Reference, then its match on Head. Repeat for at
  least three widely spaced pairs, such as both earlobes, the nose and chin. Orbit between clicks
  if needed. Backspace removes a click, Esc cancels and Enter fits. The height of a bust including
  the hair is a poor scale guide, especially with updos or long tails.
  - Freehand now projects onto a hidden linked copy. The two original objects stay where they were.
    Show the copy to check the eyes, ears and profile. Its mesh is shared, so adjust only its object
    transform. Hide the original if it blocks the view.
  - From code, `fitted, info = hs.shapes.fit_reference(mesh, source, target)` takes the two lists of
    world points in matching order. Set `scene.hairmesh.draw_reference = fitted` for drawing.
    `info["rms_mm"]` measures the landmark fit. Different faces can still need local depth changes.
- Trace its shapes with your tubes.
- Find each shape's roots by following it to where it meets the scalp.
- If its proportions don't fit your head, build the tubes on the mesh first, then move them onto your
  head, keeping each one's path, its height over the scalp and its length.
- Trace its big shapes, not its cards. A hair mesh is built from many thin cards. They're how it was
  modelled, not the shapes you want: ten cards side by side in a fringe are one or two of your tubes.
- It may have been made for another head, often without the horns, ears or ornaments of yours. Then
  it tells you nothing about how the hair meets those. Read every relation to an obstacle from the
  pictures of this head, and move the traced shapes to match them. Don't bend the hair round an
  obstacle just because the mesh's hair passes where the obstacle is.
- A clean retopo of the hair (quads running along the strands) can give the curves directly. In Edit
  mode, Alt-click edge loops that run root to tip along one section, Separate them (P > Selection),
  Object > Convert > Curve, then Object > Convert > **Hair Shapes Curves** (1.2.39; select the
  project's root as well when the scene has several projects). Each curve object becomes a group
  named after it, and each spline becomes a curve with its root first. The root is the higher end (hair
  falls from its roots), or the end on the head where the other stands clear of it (a lock swept up into
  a bun); the curves of one object vote, so they all run the same way. Don't go by the end nearer the
  head: a fringe rests its hem on the forehead while its top stands off the scalp. **Root End** sets it
  when the rule can't: Higher, Lower, or **Tips At** a mesh (the bun or ponytail the hair is gathered
  into: each curve ends at its end nearer it). **Hangs From Tie** (1.2.92) is for the hair on the
  other side of the elastic: each curve starts at the tie and is rooted on the scalp under it (see
  Flow Lines below). Hair combed from the hairline into a bun lies on the head
  at both ends, its roots above the bun at the parting and below it by the ear, so neither height says
  (the hime pullbacks). On a fan-shaped retopo piece pick the loops of one grid direction only, the
  one that runs into the bun; loops along the piece's long axis take both. The curves are
  put in order across, and open walls join them (Walls: None, Open or Closed; Segments; Bulge;
  Anchors). Loops broken at a triangle, a pole or a small hole are joined back into one curve (Join Gaps,
  30 mm): pieces sharing a vertex, or a gap that runs straight on from both ends. Where three ends or
  more meet (a whorl) nothing joins.
  A loop that ends where a triangle merges its column into the next one can't be joined. **Leave Out
  Stubs** (40 %) leaves out a curve that does not end where the curves beside it end, or it folds
  the walls between its neighbours. Since 1.2.109 a curve is judged by where it ends, not by how
  long it is. It goes when the lock runs on past its end by more than the rest of the share (60 %
  at 40 %) of the length of the curves beside it, or when it ends that far past them or away from
  every other curve. A curve that ends where its lock ends stays, however short it is. Since 1.2.111
  a curve that begins in the air, past the rim of the hair cap (the panel's Hair Cap; without one,
  the head), part-way down its lock goes too. The dialog's report counts the three kinds apart. Since 1.2.112 a curve that rounds the lock's tip and runs back along the other curves is cut where it turns, and the report says how many were. With Closed walls set it to 80 %: a curve that ends well
  before the curves beside it stretches the walls between them (see `stubs` under Hair that hangs
  from a tie, which has the rule and what was tested).
  With Root End Hangs From Tie each curve is measured from its root under the tie, its way from
  the tie to where it begins included (1.2.106).
  Open walls with Segments 1 and Bulge 0 give back the retopo's own sheet.
  **Merge Roots** defaults to zero (1.2.71). Leave it there for a tight fan that opens into a wide
  fringe. Convert preserves the columns of a single open strip or closed ring down to coincident
  boundaries. Since 1.2.108 that holds for every strip or ring of a group that shares no anchor with
  another and lies along none (see Several sheets in one group under Flow Lines).
  It checks loop numbers when marking roots so a fold near the first row grows hair only
  once. For a plain strip with distinct roots, the root edge count should equal the sum of its walls'
  Segments. Truly coincident roots still need a little separation to grow hair between them:
  **Spread Roots** (1.2.107, off at 0) moves neighbouring roots nearer than the distance you give
  apart along the root row, as little as it takes. Since 1.2.113 that includes the roots to
  either side of one curve, where the row doubles back. Roots with room stay, and so do the tips. See
  Roots that share a point under Flow Lines. With Root End Hangs From Tie it sets the curves' places in the
  tie's opening apart instead, and so their roots (1.2.159; see Roots that meet under the tie).
  A hair mesh modelled on another head (a generated bust, a base mesh) doesn't sit on yours: name that
  head in **Fit From Head**. The add-on measures how far each spot of that head's skin is from yours and
  moves every point by a smooth blend of the nearby offsets (2 cm radius), so neighbouring curves move
  alike and keep their order. Moving each point on its own crossed the curves of the long back pieces
  where the two heads differ most, and the sheet folded into bald strips. After the blend each point goes back along the skin's normal to the height it had over the old head, so nothing sinks into the scalp (the blend alone hid hair up to 7 mm inside at the nape). The hime bangs made on a
  Hunyuan bust floated 15 mm over Hime_Head at the roots and sank 3.6 mm into the forehead at the hem;
  fitted, they lie down on the scalp. Give each side of a part, and each lock that should not join its neighbour, its own curve
  object. One object across a part makes one sheet that folds over it.
- **Without a retopo: Flow Lines** (1.2.82) trace the curves straight off a raw hair mesh (a generated
  model with its colour map, or a sculpt). The way the hair runs comes from the strokes painted in the
  colour map and from the grooves sculpted in the surface. The lines follow both, spaced evenly over the
  region. From code, one call per section:
  ```python
  import shape_tools as S
  S.use("bangs-hime")                    # a scene with several projects needs it (S.projects() lists them)
  info = S.flow_group(ref, "Bangs", box=((-0.09, -0.2, 1.47), (0.09, -0.05, 1.66)))
  # info: lines, sheets (curves per sheet), walls, covered, texture, faces; then S.convert([info["group"]])
  lines, info = S.flow_lines(ref, box=...)   # only the lines (world points), no project needed
  ```
  - Pick the region with `box=` (world corners, face centres inside), `faces=` (polygon indices, or a
    vertex group's name) or `selected=True`. By hand: select the faces in Edit mode, then Mesh > **Hair
    Flow Curves (Selected Faces)** (or Object > Convert > Hair Flow Curves for all of it). That makes a
    curve object for Curves to Hair Shapes above.
  - **Hair Only** (on) leaves out skin. On the hair2 bust it removed the whole face and bust and kept
    every lock: skin has no painted streaks. Bright bands along the edges of the colour map's UV islands,
    and patches under 3 cm² (painted lashes, a lip line), go too. A mesh of hair alone is kept whole.
  - Dark or flat paint can hide an entire sculpted lock from Hair Only. In Edit Mode make a face
    inside the lock active. Return to Object Mode for the full mesh, run Hair Flow Curves and set
    **Identify Hair** to **Streaks + Active Colour** in the dialog (1.2.83).
    **Active Colour** alone also excludes distracting painted detail on the face. Colour Tolerance
    compares each base image channel separately. From code pass `hair_samples=[face_index, ...]`
    from reference ray hits and optionally `color_tolerance=0.08, include_streaks=False`. This picks
    the region. Painted Streaks and Sculpted Grooves still control the direction independently.
  - Use **Keep All** (`keep_all=True`) to keep a point at every tracing step, including tight turns.
    Point Spacing then has no effect. Coverage counts only traces that reach Shortest Line.
  - A continuous ridge can carry a line round a blunt edge and back up the underside. Pin the ends
    on the visible face with **Follow Selected Curves** (1.2.84). Select open guide curves, then
    the reference mesh last, and run Hair Flow Curves. Each spline gives one trace. Its control
    points snap to the surface in order. Add a pin at a turn or either side of a crossing. Step
    controls the new samples between pins. All stay. Lower Follow Flow if a neighbouring groove
    pulls the line sideways. Snap Distance limits how far off the surface the guide can be.
  - From code, give `flow_lines` or `flow_group` a list of root-first polylines as `guides=`.
    For a sheet, give them in order across it. The group respects that order and joins all neighbours.
    For a volume, go round it and use `walls="CLOSED"`. A guided trace has no automatic coverage score.
    ```python
    field = S.flow_field(ref, texture=False, hair_only=False)  # sculpted grooves, pins choose the lock
    guides = [S.reference_path(ref, stroke) for stroke in strokes]  # one list of world rays per line
    info = S.flow_group(field, "Fringe", guides=guides, step=.002, placement=dict(cap=cap, rise=.012))
    ```
    Reuse the field for other sections of the same surface. Read it again after changing the mesh,
    its placement, texture or mask. For individual root-first lines, `S.place_flow(line, cap=cap,
    rise=.012, depth=.001)` applies the same Freehand placement controls, keeping every point.
    For lines in order across one sheet use `S.place_sheet(lines, cap=cap, rise=.012)` (1.2.114):
    it places each line the same way and also keeps the walls between them out of an ear (see
    Measure from Cap in section 4). `flow_group(placement=)` uses it.
    For a lock that hangs past the hairline (cheek, sideburn, the hem of a fringe), add
    `root_on_cap=True` to the placement (1.2.163). The root then goes on the cap and the length stays
    off the head's skin (see Root On Cap, Length Off Head in section 4).
  - Step along a trace and Loop Step on a converted wall are separate. A coarse conversion can
    flatten a narrow part even with Keep All. Pass `loop_step=.002` to `S.group` or `S.flow_group`
    for finer loops on that group alone (1.2.85). Check the part from above. A long Root Rise
    can open a wide V. Try a few millimetres where the hair rises steeply on either side.
    Batch new groups, then convert just their ids. Unchanged sections keep their row tables.
    Since 1.2.87 you can convert as soon as the batch ends, even while the viewport is waiting
    to redraw a large lock. If a group was converted empty in an older build, select that group
    and convert it again. Its curves and walls still hold the full shape.
  - Where a raised lock crosses a sweep, the nearest surface can change halfway between two pins.
    Check the line from the side. If it jumps or doubles back, lower **Conform to Surface**
    (`conform=.35`, 1.2.86). Pins still land on the mesh. Between them the grooves steer the
    line with less pull onto the ridge. Snap Distance still applies. For small ripples in a broad
    lock use `placement=dict(relax=3, rise=.01)`. Relax eases the interior before Root Rise,
    holding both ends and keeping all the points.
  - Lines start at the region's lowest point (the tip of the longest lock), then always at the spot
    farthest from every line so far. A line stops where it leaves the region, turns more than Max Turn,
    or circles (a bun's coil). A box that cuts across a lock ends its lines at the box: take the whole
    length of the section.
  - flow_group puts walls only between neighbours that run alongside each other (Bridge 2.5 x Spacing).
    Elsewhere it starts a new sheet. One sheet across a whole region bridged a long side-lock line to a
    short fringe line, and its wall cut across the face. With Open walls, only the outside of the hair is
    used (Outside Only), not its underside. For a lock that needs every side, use walls="CLOSED".
  - **Roots that share a point** (1.2.107). Hair grows from a sheet's root row, between the roots
    of neighbouring curves. Where two neighbours' roots are one point nothing grows between them,
    however wide their wall is further along. Traced lines often share a root. A sculpted clump
    tapers to a point where it starts (at the hairline, at a part) and its lines run together
    there. And a trace that steps off the region ends on the region's nearest point, so several
    lines stop on the same corner.
    - `flow_group` now spreads such roots. In each sheet, neighbouring roots nearer than
      `root_gap` are set that far apart along the root row. The default is a quarter of `spacing`,
      and `root_gap=0` turns it off. `info["roots_moved"]` says how many moved.
    - The roots move as little as will do, about their own place and in the same order. A root
      with room on both sides stays exactly where it is. No tip moves. A moved line bends near its
      root and keeps the rest of its way.
    - A sheet whose roots are all one point (a fan from an apex) has no root row. Its roots
      spread across the way its lines fan out. A closed lock's roots spread round its ring.
    - It runs before `placement=`, so moved roots get their height over the cap like the rest.
      Through a tie the lines' ends stay: their places in the opening, and so their roots, are set
      apart there instead (1.2.159, Roots that meet under the tie). `guides=` are left alone unless
      you pass `root_gap`.
    - `S.spread_roots(lines, gap, closed=False)` does it for your own root-first lines in order
      across, and returns the lines and how many roots moved. By hand: Curves to Hair Shapes >
      **Spread Roots**.
    - Seen on hair15 before this: a band of short hair combed back from a hairline, traced at
      `spacing=0.004`, gave 73 lines and 65 walls in 8 sheets. 22 walls joined two curves whose
      roots were under 0.1 mm apart, 30 under 0.5 mm. Nine lines in a row started at one point,
      six at another and six at a third. The mesh had 49 root edges where 65 walls of 2 segments
      would give 130, and hair grew in two patches. A fringe that fans from one point at the
      part had 38 curves, about 10 root gaps of 0.0 mm and `hs_roots` 66 of 74.
    - Checked on those 73 lines as traced, without placement, not yet on hair15 itself. At the
      default 1 mm, 47 roots move, 5.7 mm at most and 1.8 mm on average. The smallest gap between
      neighbours goes from 0 to 1.0 mm. No tip moves. The lines are 1 to 7 cm long and their
      lengths change by -8 to +11 %. Converted with each sheet as a group of its own: 96 root
      edges before, 130 after.
    - **Several sheets in one group keep their root rows** (1.2.108). Before, Convert kept every
      column only where the group was one sheet (1.2.71). In a group of several, every sheet was
      welded, sewn and cleaned of slivers by distances that are shares of the loop step: 4 % for
      the weld, 6 % for the weld between sheets and for what lies on an open edge, 40 % along a
      seam. Roots 1 mm apart with two segments make columns 0.5 mm wide, which is under 4 % of a
      14 mm loop step. Now a sheet or closed lock that shares no anchor with another lock of its
      group, and lies along none, converts as it would in a group of its own. Sheets that only
      meet in a point count as apart: a contact shorter than 0.4 loop steps. Sheets that lie
      along each other, share an anchor, or have an anchor on each other's curve convert
      together as before.
      - Seen on hair15 with 1.2.107. One `flow_group` call over a band of short hair along a
        hairline, with `segs=2`, `spacing=0.004` and `placement=dict(cap=cap, rise=0.003)`, gave
        73 lines in 8 sheets `[1, 2, 39, 5, 22, 1, 2, 1]`, 65 walls and `roots_moved` 47. The
        mesh had 811 vertices and `hs_roots` 59 where 130 were expected. Its 3,816 strands grew
        in three patches with bald hairline between them. The same call with `bridge=30` made
        one sheet of 72 walls: 1,003 vertices, `hs_roots` 142 of 144 and 9,432 strands along the
        whole hairline.
      - The 1.2.107 notes had the same 73 lines, as one group of 8 sheets on a test head, at 71
        root edges before spreading, 105 after and 124 with `root_gap=.002`.
      - Measured for 1.2.108 on those lines as traced, as one group of 8 sheets on a test head,
        not yet on hair15 itself. Spread to 1 mm, before: 105 root edges at a loop step of 5.8 mm
        and 66 at 14.4 mm. Now 130 of 130 at both, with the vertices and faces the sheets have
        one group each (1,522 and 1,358; 748 and 606). Without spreading: 62 and 45 before, now
        94 at both, as sheet by sheet.
      - Which step took the columns, on the spread lines at 14.4 mm: with only the welds 74 root
        edges were left, with only the sewing 43, with welds, sewing and slivers 66. At 5.8 mm:
        117, 116 and 105. The sewing welds a vertex that lies within 6 % of a loop step of an
        edge of its own open rim to the nearest vertex within 40 % along it. That closes a
        narrow root row onto itself.
      - Two pairs of the band's sheets meet in a point and none lies along another. One sheet's
        root is on another's tip, and two sheets' end roots are 0.03 mm apart after spreading.
      - A sheet that stands apart also reads its loops (`hs_row`) from its own grid. A root on
        another sheet's tip could take that sheet's last loop and grow no hair. With the sheets
        converted apart but their loops read the old way, the unspread lines at 14.4 mm had 93
        root edges as one group against 94 sheet by sheet. Now 94.
      - Tests, at a loop step of 14.4 mm with roots 1 mm apart and `segs=2`. Three sheets apart
        in one group: 32 of 32 root edges and 175 vertices, as the three alone (before: 13 and
        156). Three sheets that meet in points: 24 of 24 (before: 9). Two sheets along one seam,
        a sheet rooted along another's edge, and two sheets with a welded root convert to the
        same mesh as in 1.2.107 (79, 68 and 128 vertices; 10, 7 and 7 root edges). A group of a
        seam pair and a sheet apart keeps the pair as it was and the third sheet whole.
      - Still compare the mesh's `hs_roots` with walls x segments. Sheets that lie along each
        other fall short as before: build each of those as a group of its own.
    - **Sheets that meet in two points are built apart too** (1.2.113). Two sheets of one
      `flow_group` call can begin on one corner and end on another, with a few millimetres
      between them on the way. 1.2.108 took any two touching spots further apart than 0.4 loop
      steps for sheets that lie along each other, so both were welded and sewn together and
      lost root columns. Now two sheets lie along each other only where a run of vertices
      that follow each other along one sheet's edges all lie on the other.
      - Seen on hair15 with 1.2.111: one `flow_group` call for a band of short hair along a
        hairline, open walls, `segs=2`. The mesh had far fewer root edges than walls x
        segments. Traced from three slightly different face sets the same band converted with
        all of them. So the loss came from how the lines fell into sheets.
      - Measured on that group's saved curves, rebuilt as one group on a test head, not on
        hair15 itself. With 1.2.112 it fell short at every loop step tried from 5.5 to 24 mm,
        and gave the count seen on hair15 at 10.5 to 11.5 mm. Two of its sheets were taken
        for lying along each other. They touch at one root corner and one tip corner and
        run a few millimetres apart between. The others were already built apart.
      - With 1.2.113 the rebuilt group has every root edge its sheets have one by one, at
        each loop step from 4 to 22 mm. That was still two short of walls x segments, for
        the reason in the next point.
      - Test, at a loop step of 14.4 mm with `segs=2`: a sheet of six curves, and a sheet of
        five that begins on the first's last root, ends on its last tip and bows 3 mm away
        between. As one group: 18 of 18 root edges and 118 vertices, as the two alone.
        Before: 7 root edges and 107 vertices. The tests of 1.2.108 give the same meshes as
        before (sheets along one seam, a sheet rooted along another's edge, a welded root).
      - What it does not do: a sheet only two loops long has its root and its tip one edge
        apart, so a root corner and a tip corner on another sheet still count as a run. On
        the rebuilt band that began at a loop step of about 23 mm. Pass a finer `loop_step=`
        for short hair.
    - **A root row that doubles back is spread** (1.2.113). Two lines can stop on one corner
      while the line between them in the order across stops beside it. Every neighbour then
      has its room, so nothing was spread. But the walls to either side of the middle line
      have the same root row, and the mesh has it once: two root edges fewer for `segs=2`.
      - `flow_group`, `S.spread_roots`, `S.spread_placed` and Spread Roots now also set apart
        the roots to either side of one root when those lie nearer than the gap. The later
        one goes on past the middle root. As before the roots move as little as will do,
        roots with room stay, and no tip moves. `roots_moved` counts them.
      - A row that only zigzags is left alone: roots two apart in the order that lie apart
        across the row are no fold.
      - On the band above, one sheet had such a pair of roots on one point. With its saved
        curves spread at 1 mm (a few roots moved, each under 1 mm, and no tip) the rebuilt
        group had walls x segments root edges at loop steps of 4.5 to 20 mm. This was spread after placement and without the cap, not rebuilt with
        `flow_group` on hair15.
      - Tests: seven lines 4 mm apart, the third and the fifth from one point and the fourth
        from 1.5 mm past it. `spread_roots` at 1 mm moves those three (0.5, 1.0 and 1.5 mm)
        and sets them 1 mm apart in a row. Through `flow_group`: 10 root edges of 12 with
        `root_gap=0`, and 12 of 12 by default with `roots_moved` 3.
    - **Placement can bring roots together again** (1.2.108). `placement=` takes each root to
      the cap's closest point. Roots that lie past the cap's rim land on the rim, and those
      nearest one corner of the rim land on that corner. `flow_group` now sets the roots of each
      sheet that placement left under 95 % of `root_gap` apart to `root_gap` again, along the
      placed root row and at their height over the cap. `info["roots_moved_placed"]` says how
      many moved. Roots that kept their room stay where they are, and so does every tip. For
      your own lines: `S.spread_placed(lines, gap, cap=cap)` after `S.place_flow`.
      - Seen on hair15 with 1.2.107, in the band above. After `placement=`, three of the 72 gaps
        between neighbouring roots were 0.0, 0.1 and 0.2 mm and a few were 0.6 to 0.9 mm. Before
        placement none was under 1.0 mm.
      - Tests. A flat cap whose rim rises to a corner, with 25 roots 6 mm past the rim: placement
        leaves six gaps of 0.0 mm. Set apart again, every gap is 1.0 mm or more and every root is
        on the cap. 13 roots moved, and the 12 with room did not. A row that runs on past the end
        of a cap puts 14 roots on its corner. They are set 1 mm apart back along the rim from
        the corner.
      - Not yet tried on hair15's cap. On the band's 73 lines with a stand-in cap cut 2 mm inside
        the root row, placement closed 28 of 65 gaps, the lowest to 0.0 mm. Set apart again the
        lowest was 0.95 mm. 51 roots moved, 9 mm at most, and no tip moved.
    - Test: a triangle whose 23 traced lines all run up to its apex makes 22 walls. With
      `root_gap=0` the mesh has 30 root edges. By default it has 44, two for every wall.
  - **Hair that hangs from a tie** (1.2.92: a ponytail, a pigtail, the plume above one). Its traced
    lines start where the hair leaves the elastic, in mid-air, and hair grows only from the cap.
    Pass the elastic:
    `S.flow_group(ref, "Pigtail", faces=..., walls="CLOSED", tie=tie, cap=cap, stubs=.8)`.
    Every line then starts at its end by the tie, gets a root on the cap under the tie and passes
    through the opening. The lock keeps its cross-section, scaled to fill 70 % of the opening, so
    walls don't cross on the way down and the roots lie apart. By hand: Curves to Hair Shapes >
    Root End > **Hangs From Tie**, then pick the tie. The hole runs along the tie's local Z, as
    `hs.tie` makes it. An Empty at the spot works too, its display size the opening. Opening
    Fill and Keep Every Traced Point sit under Tie (1.2.174, see "Keep Every Traced Point and
    Opening Fill by hand").
    - A trace over a whole plume can run up one lock, past the tie and on down the next: it is cut at
      the tie. One that rounds a blunt tip and comes back up the other side is cut at the tip.
      `S.tie_lines(lines, tie)` does both for your own lines. `S.through_tie(lines, tie, cap)` adds
      the roots.
    - **A short piece on a flick** (1.2.115). A line's root is its end nearer the tie. Where a lock
      flicks back towards the tie, a short piece traced along the flick has its tip nearer the tie
      than its other end. Rooted from its tip it runs from the tie straight to the lock's tip and
      back up the flick. Grown, that shows as loose strings beside the tail.
      - Now the lines beside a piece tell which way it runs. A line that begins by the tie (its
        near end under half as far from the tie as its far end) is sure of its way. Every other
        line runs the way the nearest settled lines alongside it run. Where none lies alongside,
        the line whose ends differ most in distance from the tie goes by that distance and tells
        the rest.
      - `info["tie_turned"]` says how many lines begin at their further end for this.
      - `info["tie_unsure"]` says how many lines had both ends about as far from the tie (they
        differ by less than a quarter of the way between them) and no line of a clear direction
        alongside. Those go by the distance, as before 1.2.115, the same way as each other where
        they lie together. That is a guess. When it is not 0, call `flow_group` again with the
        faces of the lock those pieces lie on as well, so its long lines are in the same call.
      - `info["tie_kinks"]` (1.2.120) lists the curves made, as indices into `info["curves"]`,
        that have a kink on their way from the tie to where their line begins: a doubled point,
        or a turn of more than 60 degrees within one step either side of a point. Since 1.2.124
        it also lists a curve whose way turns one way and back by more than 60 degrees in all
        within four radii of the opening along it, where no single turn need be sharp (an S, see
        "An S where the way from the tie meets its line" below). The same key, because the
        answer is the same: `[]` is what a sound lock gives. A curve listed there grows as a
        squiggle, a spike or a wave across the lock: look at it, and do not grow the lock
        before it is mended or left out. Not looked at: the root's way up to the opening, the
        first five radii of the opening after it (hair turns out of an elastic and into a lock
        that begins beside it there, by design), and the traced line's own turns after its
        first point (for an S: further than two radii past it).
      - `info["tie_hooks"]` (1.2.124) lists the curves, as indices into `info["curves"]`, whose
        traced line lost its first point or two as a hook. Such a curve ends in the rest of the
        line. See the same note. To keep those points, and the points inside the opening, pass
        `keep_points=True` (1.2.168, see "Keep every traced point through a tie").
      - `info["tie_straight"]` (1.2.120) lists the curves whose line begins part-way down the
        lock beside another and still went from the tie straight to its beginning, because the
        way down the lock would have had a kink. See "A way is kept off the head only where the
        head is" below.
      - `S.through_tie(lines, tie, cap, report=)` with a dict fills `report["kinks"]`,
        `report["straight"]` and, since 1.2.124, `report["hooks"]` with indices into its lines.
      - `S.tie_lines(lines, tie, report)` with a dict fills `report["turned"]` and
        `report["unsure"]` with indices into the lines it returns. Give it all the lines of the
        tail in one call. A few lines at a time have nothing beside them to tell.
      - Not named: a piece alone in its call whose tip is clearly nearer the tie than its
        beginning (by more than that quarter). It goes by the distance, tip first. Nothing in
        one line tells that, so trace no piece of a flick alone.
      - Curves to Hair Shapes > Hangs From Tie does the same and names the unsure curves' count
        in its report, and since 1.2.120 the count of curves with a kink on the way from the tie
        (since 1.2.124 an S-bend counts). Since 1.2.174 it also counts the traced points it left
        out (hooks among them), or with Keep Every Traced Point the hooks it kept.
      - Checked on the traced lines of one hair15 pigtail lock, in background, with a sphere
        standing in for the head. Of its 15 lines one is a 6.6 cm piece along the flick, its
        ends 29.7 and 29.9 cm from the tie, the tip the nearer. Before, it began at the tip.
        Now it ends there, on the same point as the long lines. Leave Out Stubs at 0.8 kept all
        15 lines before and after. Two more such pieces traced alone: `tie_unsure` 2, and they
        lie as before. Traced with the 15: all three turned, ending within 3 mm of the tip, all
        17 kept. Not run: the real head, the scene, growing the hair.
    - `stubs=.8` leaves out lines that don't end where the lines beside them end, as Leave Out
      Stubs does. A closed plume traced with its stubs, and with a line that went round its tip
      left whole, grew flat fins beside the tip. `info["stubs"]` says how many lines went,
      `info["stubs_short"]` how many of them as stubs, `info["stubs_off"]` how many as strays
      and `info["stubs_late"]` how many as late starters (1.2.111). `info["stubs_cut"]` says how
      many lines were cut where they turn back (1.2.112). Those stay and are not in `stubs`.
    - **Read `info["ends_short"]` after every `flow_group` on a closed lock** (1.2.125). It lists
      the curves that STAYED and end short of the lines beside them: `[(n, share), ...]`, `n` an
      index into `info["curves"]`. `share` is how far the lock runs on past that curve's end, as
      a share of the length of the lines beside it, to three places. With `tie=` it is 1 − the
      curve's length ÷ the lock's full curve length, the way up from the root under the tie
      counted in both. It is the figure Leave Out Stubs holds against 1 − `stubs`.
      `info["stubs"]` says only what went: `stubs=.4` keeps a curve that ends up to 60 % short
      and reports `stubs` 0.
      - Every kept curve with a share over 0.1 is listed, whatever `stubs` is, with `stubs=0`
        too. `[]` is what a lock whose curves end together gives.
      - What a listed curve does to the hair: the walls beside it stretch along the lock, and
        the strands on them run across it. That is the ladder in the note "On hair15 three of
        a pigtail's ten closed locks grew a ladder" below, with the measurements under it.
        Converting does not mend it. Leave the curve out before you grow the lock.
      - To leave a listed curve out, call `flow_group` again with `stubs` = 1 − share + 0.01:
        0.69 for a share of 0.32. That leaves out that curve and every curve listed with a
        larger share, and no curve with a smaller one. Then read `ends_short` of the new call.
        With `tie=` this is exact. Without a tie it is exact for a `stubs` of 0.8 and over, and
        at any `stubs` on a lock narrower than a fifth of its length. On a wider sheet a `stubs`
        under 0.8 reads where the lock ends off more lines to either side and can judge a line
        otherwise.
      - Do not raise `stubs` past what the listed curves need. Through a tie the curves on one
        side of a lock come out shorter than those on the other, by their ways up from the
        root: 5 % on a test lock 16 mm across, up to 9.5 % on one 4 cm across. Those are full
        curves, and they are why nothing under 0.1 is listed.
      - On an open sheet a listed line can be the hem's own slant and no stub: neighbours that
        end more than a tenth of their length apart. The test sheet with a slanted hem (16
        lines 8 mm apart, 5 to 13 cm long) lists none. Its shortest line scores 0.096. Look at
        the line before raising `stubs` there.
      - Not given with `guides=`: those lines are taken as given. With `tie=` and `stubs=0` the
        call now measures the curves' ways as `stubs` over 0 always did, so it takes longer
        than before.
      - Curves to Hair Shapes names the count and the largest share in its report when Leave
        Out Stubs is over 0: "1 kept that ends short of the lines beside it, by up to 30%:
        Leave Out Stubs over 0.70 leaves the shortest out". At 0 it does not measure, and it
        does not say which curves.
      - Tests (made-up lines). A closed lock 2 cm across: eight lines of 30 cm, one that ends
        30 % short and one 62 % short. `stubs=0`: all ten stay, the two are listed with 0.3
        and 0.62. `stubs=.4`: the second goes, the first is listed. `stubs=.8`: both go, `[]`.
        `stubs=.39` leaves out the second, `.37` neither, `.71` both, `.69` the second only. A
        line that ends 8 % short is not listed. A wedge of 28 lines that meet in one tip and
        the slanted sheet: `[]` at 0, 0.4 and 0.8. Through a tie: eight lines of 30 cm from 3 cm
        below the tie, one of 19 cm and one of 5 cm, listed with 0.32 and 0.68; at 0.4 the
        second goes. Twelve lines that begin 5 to 23 cm below the tie and end together: `[]`.
      - Checked on the three hair15 locks of the ladder note, in background Blender, on the real
        head and cap meshes and the traced lines as recorded (11, 7 and 15 lines). At
        `stubs=.4` nothing goes. `ends_short` lists one curve of the first lock, 29.2 cm with
        0.323, one of the second, 19.2 cm with 0.562, and two of the third, 31.1 cm with 0.24
        and 35.7 cm with 0.129. So 0.69, 0.45 and 0.77 leave the first-named out. At `stubs=.8`
        each lock loses that one curve. The lists are then `[]`, `[]` and the 35.7 cm curve with
        0.129, beside curves of 38.4 to 42.6 cm. It goes at 0.88.
      - Not run: the scene, `flow_group` on the sculpt, growing those locks again. Not looked
        at: whether a curve 13 % short still shows as a ladder. The made-up lock of 1.2.103
        with a curve 15 % short had mesh edges of 26 mm where the whole lock has 5 mm.
    - **A line is judged by where it ends, not by how long it is** (1.2.109). It works for any
      lock or sheet, with or without a tie.
      - A **stub**: the lock runs on past the line's end by more than 1 − `stubs` of the length
        of the lines beside it (20 % at 0.8).
      - A **stray**: the line runs on that far past where the lines beside it end, or runs
        against them there (it rounded the tip and came back up), or its end is away from every
        other line.
      - A line that ends where its lock ends stays, however short it is.
      - Beside a line's end are the lines that pass within a fifth of the length there (within
        1 − `stubs` of it where that is more), and always its two nearest lines. A closed lock
        is thinner than that, so all its lines are beside each other. Across a wide sheet only
        the lines near each other are. Where the lock ends there is read off the half of them
        that runs on furthest. So half of them can be stubs, and one overlong line does not
        move the others. It reads the lines' own places, not their order across: a short line
        comes out at an end of that order.
      - Lines that hang side by side from one height come out as before: there a line ends short
        by the length it lacks. Tested on a made-up lock that hangs from no tie: eight lines of
        33 cm, two of 20 and 23 cm and seven shorter. It loses all nine short lines at
        `stubs=.8`, and the seven at `stubs=.4`.
      - Before 1.2.109 a line went when it was shorter than `stubs` × the lock's full length
        (the median of the longer half of its lines, 1.2.102; before that the median of all).
      - Seen on hair15 with 1.2.107 and 1.2.108, pointed locks along a hairline. Each lock's
        lines start along a slanted stretch of hairline and meet in one tip. One lock had 29
        lines of 2.5 to 7.6 cm. 28 of them ended within 1 mm of the tip, so their lengths
        differ by a factor of three and all of them are real. A share by length took the short
        ones that do reach the tip, or at a lower share took nothing. The 29th line ended 35 mm
        from the tip and was the longest, so no share by length took it. As a curve of the
        closed lock it made a folded wall. Other locks of the row had 26 lines with one such
        stray, and 19 with two. Built by hand from the lines whose tips lie in the lock's main
        cluster of tips, 12 of 13 locks converted with `hs_roots` equal to walls × segments.
      - Tested for 1.2.109 on made-up lines, not yet on hair15:
        - 28 lines of 2.5 to 7.6 cm that meet within 1 mm of one tip: none goes at 0.4 to 0.95.
          By length 14 of them went at 0.8.
        - The same with a long line that ends 35 mm from the tip. Past the tip, or beside it:
          it goes as a stray. Back at the lock's flank, where the lock runs on: it goes as a
          stub. That holds at 0.6 and 0.8. At 0.4 it stays, because 35 mm is under 60 % of
          the lines' length. By length it stayed at every share.
        - Nine lines side by side, one ending at 60 % of the way: it goes at 0.8 and stays at
          0.4, as by length.
        - A sheet with a slanted hem, 16 lines 8 mm apart and 5 to 13 cm long: none goes at
          0.4, 0.6, 0.8 or 0.9. By length 3 went at 0.6, 7 at 0.8 and 9 at 0.9.
        - Eleven lines of 12 cm that meet in one tip, one ending 17 mm before it (14 %): it
          stays at 0.8 and 0.85 and goes at 0.87 and 0.9.
        - A line twice as long as the lines it hangs beside goes as a stray, and the others
          stay. Before 1.2.109 it stayed.
      - What it does not do (made-up lines again):
        - A hem may slant, but the lines beside each other must end less than 1 − `stubs` of
          their length apart. The slanted sheet above loses 9 of its 16 lines at 0.95 (by
          length 10). The same slant on six lines, steps of 16 mm between neighbours 8 mm
          apart, loses its shortest line at 0.8 and two lines at 0.6.
        - Several lines that end together are a place where the lock ends. In a sheet of eleven
          lines 8 mm apart and 10 cm long, one, two or three neighbours that end at 60 % all
          go at 0.8. Of four or five such neighbours only the outer two go, and the rest stay
          as stubs. In a closed lock of twelve lines of 33 cm round a ring 4 cm across, three
          or five neighbours of 20 cm all go at 0.8 and 0.9.
        - If fewer than two lines would stay, none is left out.
        - Lines of another lock that pass beside a line's end count as its lock. Eight lines of
          6 cm traced with eight of 27 cm that pass 4 mm behind their ends all go at 0.4 and
          0.8, as they did by length. Trace one lock or one sheet per call where they overlap.
    - **A line that begins in the air part-way down its lock is left out too** (1.2.111), as a
      late starter. Pass the cap for this: `cap=cap`, or `placement=dict(cap=cap, ...)`.
      - Hair begins on the scalp only. A line begins **in the air** when its first point is more
        than 8 mm from the cap and the cap's nearest point is on its open rim: past the edge of
        the scalp. It is a late starter when the lines beside its beginning have by then run
        more than 1 − `stubs` of their length. That is read off the half of them that has run
        furthest, so lines that begin late together don't vouch for each other.
      - A line that begins over the cap stays, however late it begins: hair can root there.
        The short lines of a wedge on a slanted hairline begin on the rim beside long lines that
        are well on their way, and all of them are real. A lock whose lines all begin in the air
        at about the same place stays whole too: it comes out from under the hair above it.
      - Without `cap=` or a placement cap the project's head is the surface. A head has skin
        where no hair grows, so a line beside the cheek begins over it and is not judged, and a
        closed head has no rim at all. With no surface, and with `tie=`, no beginning is judged.
        Curves to Hair Shapes uses the panel's Hair Cap, else the head.
      - Seen on hair15 with 1.2.109: four pointed locks beside the cheek, from under a fringe,
        each traced with open walls, `stubs=.8` and placement on the cap.
        - A leaf-shaped lock of 14 lines. Twelve of 9.0 to 9.6 cm begin 11 to 14 mm from the
          cap. Two of 3.7 and 4.0 cm end in the tip with them but begin on the lock's widest
          part, 27 and 28 mm from the cap, 1.8 mm beside a line that is 5.1 cm into its 9.1 cm.
          1.2.109 kept both. Placement took their roots to another stretch of the rim, 34 mm
          from the other roots. They became a sheet of their own (sheets [2, 12]), 6.4 cm long,
          and hair ran from the sideburn across the cheek to the lock's tip.
        - A lock of 17 lines: three of 5.2 cm began about 2 cm down it and ended in its tip.
          1.2.109 kept them as a second sheet along the first (sheets [3, 11]), and the mesh had
          `hs_roots` 11 of 24.
        - A lock with two lines of 3.8 cm that begin on the cap itself, 4 mm inside its rim,
          and end in the tip. They are hair and stay, in 1.2.109 and now.
      - 1.2.111 was run on those locks' saved lines, with each line's distance to the cap as
        measured then. It was not rebuilt in the scene. At 0.8 the first lock keeps its 12 lines
        (2 late), the second 11 (3 stubs, 3 late), and the lock that begins on the cap all 11.
        At 0.4 the first lock loses only one of its two, and at 0.6 the second keeps its three:
        2 cm is under 40 % of its 7.4 cm.
      - Tested on made-up lines and a flat open cap (`tests/flow.py`):
        - A leaf-shaped lock that begins 15 mm past the rim, twelve lines of 9 cm, with two
          that begin together half-way down: both go at 0.6, 0.8 and 0.9, the twelve stay, one
          sheet. At 0.4 both stay. The same two beginning over a cap stay.
        - 28 lines of 2.5 to 7.6 cm with their roots on a slanted rim, meeting in one tip: none
          goes at 0.4 to 0.95. Judged as if they began in the air, some went at 0.9.
        - Lines up to 6 mm past the rim count as on the hairline, and from 9 mm as in the air.
        - Traced with `flow_group`: ten strips 4 mm apart, two of them beginning 4.5 cm lower.
          With `cap=` or a placement cap the lines on those two go and the rest is one sheet.
          With only a closed head they stay and make a second sheet.
      - What it does not do: where the lines are sparse a late line at the lock's edge has too
        few lines beside it. With the same strips 7 mm apart only one of the two went.
    - **Two short lines that end beside each other, away from every other line, go as strays**
      (1.2.111). Each was the other's nearest line, so neither ended alone, and neither was
      measured against the lock. Such a line is now judged by length, as before 1.2.109: it
      goes when it is shorter than `stubs` × the full length of all the lines. A pair as long
      as the lock stays.
      - Seen on hair15 with 1.2.109: a lock of 13 lines, eleven of 4.3 to 5.1 cm and two of 1.6
        and 1.3 cm. The two begin on the lock's root row and end 14 mm or more from every
        other line, 2 to 3 mm from each other. 1.2.109 kept them as a sheet of two.
      - On the saved lines 1.2.111 leaves both out at 0.4, 0.6 and 0.8. Tested on a made-up
        lock of eleven lines of 5 cm with two of 1.5 cm that leave it sideways: both go at 0.4
        to 0.9, and two of 5 cm stay at 0.8.
    - **A line that rounds its lock's tip and runs back along the lock is cut at the turn**
      (1.2.112). The part up to the turn stays. Without a tie, with `stubs` above 0.
      - A trace can climb a pointed lock to its tip, turn there and run back down the other
        side. Its end is then beside the roots of the lines that lie there. As a curve of the
        lock it pulls the walls beside it from the tip back down the lock.
      - Before, such a line stayed whole. Each line beside its end ran on past that end to the
        tip, and it ran on about as far past theirs, so by the difference it ended where they
        do. The rule that a line running against the others is a stray was only read when that
        difference was large.
      - Now it is cut where it turns: at its point nearest the ends of the lines it runs back
        along. The part up to the turn begins at its own root and ends where the lock ends, a
        line like the others. The part past the turn lies along lines that are already there,
        so cutting loses no hair. Leaving the whole line out would lose its root's place in
        the root row.
      - How it is told. A line runs back along another when each runs on past the other's end
        by more than 1 − `stubs` of the length of the lines there (a fifth at most, also at a
        low `stubs`), and it runs against the other at its own end. It has turned back when
        that holds for more than half the lines beside its end, and most of those have not
        turned back themselves.
      - Lines that all bend or hook together (a curl, a flick) are not cut: they end beside
        each other's ends and run the same way there.
      - `ops_curves.cut_turned_back(lines, share)` does it for root-first lines and returns the
        lines and how many were cut. `judge_ends` and `leave_out_stubs`, given such a line
        uncut, say `'off'` and leave it out.
      - Seen on hair15 with 1.2.111: a pointed lock on the hairline, closed walls, `stubs=.8`.
        Its longest line climbed to the tip the other lines share, turned and ran back down the
        lock's other flank. Every line stayed, and a wall was stretched from the tip down the
        flank with hair across it.
      - 1.2.112 was run on that lock's saved lines, not rebuilt in the scene. At 0.4, 0.6, 0.8
        and 0.9 that one line is cut at the turn, the part kept ends beside the tip, and every
        line stays. Another saved lock of the same row loses the same lines as in 1.2.111. On
        the other saved line sets (four locks beside the cheek, three traces of a band)
        nothing is cut and no verdict changes.
      - Tested on made-up lines (`tests/flow.py`):
        - 28 lines of 2.5 to 7.6 cm that meet in one tip, and a 29th that passes 4 mm beyond
          the tip and runs back. Up beside the longest line and 2.7 cm back along the
          shortest, or up beside the shortest and 3.5 cm back along the longest: it is cut at
          0.4, 0.6, 0.8, 0.9 and 0.95, the part kept ends within 4.5 mm of the tip, and all 29
          stay.
        - A line that leaves that lock and comes back to its flank without passing the tip is
          not cut. It goes as a stub, as before.
        - Twelve lines 4 mm apart that all round one turn and come 3 cm back, the two legs 3, 6
          or 20 mm apart: none is cut and none goes, at 0.4, 0.8 and 0.9. Eleven straight lines
          with one that hooks like that: it is cut at the turn and all twelve stay.
        - A closed lock of twelve lines of 12 cm from a ring 2 cm across to one tip, and a
          thirteenth that rounds the tip and comes 4 cm back up the far side, built with
          `flow_group`. Kept whole (`stubs=0`) the longest mesh edge is 31 mm. With `stubs=.8`
          it is 18 mm, `stubs_cut` is 1, and the mesh is the one the lock has when that line
          is given already cut.
        - Curves to Hair Shapes makes 29 curves of the 29 lines, every one ending at the tip.
      - What it does not do:
        - `guides=` are taken as given and `tie=` has its own cut (`tie_lines`).
        - Two halves of a sheet that run against each other are left alone: neither half is
          the lock.
        - Lines that hook back together but end at different heights can still lose lines,
          as in 1.2.111. Tested: the twelve lines above with their ends 0 to 12 mm apart lose
          4 lines at 0.8 with legs 6 mm apart and 10 with legs 3 mm apart, none with legs
          20 mm apart, and none at 0.4. There a line's end is nearer another line's first leg
          than its end. Trace such a flick with `stubs=0` or a low share.
    - **With a tie, a line is measured as the curve it becomes** (1.2.106): from its root under
      the tie, through the opening and along the way to where its trace begins, then the trace.
      Before, only the trace counted. A lock that shows on a sculpt in pieces, between the locks
      lying over it, gives lines that begin at different heights, and their traced lengths don't
      say where they end. Every line of the call is then beside every other, and a line ends
      short by the curve length it lacks. That is unchanged in 1.2.109, which adds only that a
      curve much longer than the rest, or one whose end is away from every other line, goes as a
      stray. Without a tie a line is judged by where its end lies among the other lines.
      - Seen on hair15 with 1.2.102 and `stubs=.8`. One pigtail lock shows in three pieces that
        begin 5, 11 and 20 cm from the tie. Its 17 lines were traced 4 to 9 cm long. The 7 under
        7.0 cm went (80 % of 8.8 cm). The 10 that stayed made curves of 16 and 23 cm and eight
        of 33 to 34 cm: the two pieces nearer the tie ended 19 and 11 cm above the others, and
        the lock still grew strands across it. So 1.2.102 did not mend that lock. Another lock
        of the pigtail has 54 lines, and 27 went: lines that begin lower on the lock are short
        as traced but make full-length curves. With `stubs=.4` in 1.2.101 it had 51 curves, 50
        of them over 80 % of the full curve length (45.6 cm).
      - Tested for 1.2.106 on a made-up lock, not yet on hair15. Eight lines of 9 cm begin 20 cm
        below the tie, lines of 4, 5 and 6 cm begin with them, and pieces of 7, 8 and 4 cm begin
        5, 11 and 16 cm below it. The eight make curves of 32 to 33 cm, the three pieces 18, 22
        and 23 cm. At `stubs=.8` the three pieces go and the other eleven stay. Twelve lines that
        begin 5 to 23 cm below the tie and all end at the same height: none goes at 0.2, 0.4,
        0.6 or 0.8. By their traced lengths six of them would at 0.8.
      - The share is of the whole curve now, the way up from the scalp included. The lines of 4
        to 6 cm in that test end 3 to 5 cm above the others and make curves of 28 to 30 cm, over
        80 % of the full curve, so they stay at 0.8. Those of 4 and 5 cm go at `stubs=.9`.
        A test lock whose lines all begin 3 cm below the tie has a way of 6 to 10 cm on every
        line: its line of 23 cm beside eight of 33 cm is a curve of 32 cm beside curves of 39 to
        43 cm, 80 % of the full curve, and stays at 0.8.
      - So a line that ends a little short of a tip takes a high share through a tie. Seen on
        hair15 with 1.2.108: a plume's petal of 11 curves, one ending 17 mm before the tip the
        others share, at 94 % of the full curve. It stayed at 0.8, and by the rule it goes
        only above 0.94. Tested for 1.2.109 on a made-up lock of 12 cm below the tie, curves of
        about 20 cm: the line that ends 17 mm short stays at 0.8 and goes above about 0.92.
        Without a tie the same line on 12 cm lines goes above 0.86.
    - On hair15 three of a pigtail's ten closed locks grew a ladder of strands across the lock. They
      were built with `stubs=.4`. Each had a curve much shorter than the rest: 49 %, 66 % and 70 %
      of the lock's median length. Locks whose curves all reach about 75 % had none. Rebuilt with
      `stubs=.8`, the second lock had 8 curves of 41 to 44 cm and clean strands. Since 1.2.125
      `info["ends_short"]` names such a curve in the report of the call that kept it (above).
    - Why a short curve does that (measured for 1.2.103). Every curve of a lock gets the same
      number of loops. A short curve's loops are packed into its own length. So a loop of the wall
      beside it joins a point on the short curve to a point much further down its long neighbour.
      The wall stretches along the lock, and it bulges by a share of that stretch. Test: nine
      curves round a ring 2 cm across, `segs=2`, `bulge=.15`, eight of them 33 cm long. With the
      ninth also 33 cm the longest mesh edge is 5 mm, and nothing lies further than 1.0 cm from
      the lock's middle. With the ninth at 28 cm: 26 mm and 1.7 cm. At 23 cm: 52 mm and 2.4 cm.
      At 16 cm: 89 mm and 3.5 cm. No strand leaves its column of the mesh. The strands across the
      lock are the columns of the stretched walls. Even Roots adds strands where columns lie that
      far apart: 24 of that last lock's 60. That lock's strands end a step apart all the way from
      16 to 33 cm down, like rungs.
    - The same through a tie: ten lines round a ring 4 cm across, eight of 26 cm, one of 16 cm and
      one of 9 cm. With every line kept the longest mesh edge is 90 mm and the walls reach 3.8 cm
      from the lock's middle. Without the 9 cm line: 57 mm and 2.7 cm. Without both: 14 mm and
      2.1 cm, as far as the lock itself reaches. (In 1.2.103, which judged the traces alone,
      those were `stubs=.4` and `stubs=.8`.) Converting does not mend a short curve. Leave it out.
    - Several locks from one tie (spikes fanned over a pigtail): trace the cluster once with
      `S.flow_lines` over every face past the tie. Turn the lines root first with one
      `S.tie_lines(lines, tie, report)` over all of them, then group them by where their tips
      (their last points) meet. Give each face to the lock of its nearest line and call
      `flow_group` once per lock. Lines that end on the region's edge, not at a tip, belong to the
      tail below. On a sculpt this split a plume into its four locks with no lasso.
      - Turn all the lines in one call, before grouping (1.2.115). The tip of a short piece on a
        flick is told by the long lines beside it. Before 1.2.115 such pieces came out tip first,
        their last points lay at the other end of the flick, and they fell into a lock of their
        own: on hair15 two pieces of 6.7 and 6.8 cm made a lock of two.
      - A line that `report["unsure"]` still names has no tip to group by. Put it in the lock of
        the line nearest it. A lock made only of such lines is not a lock: give its faces to the
        lock beside it.
    - Comb the scalp sections to end inside the opening, a few millimetres before the tie's plane.
      The hair that hangs from it starts under them, so nothing shows of its way up from the scalp.
    - From the opening each line leaves along the hole, then turns for where its lock starts. Since
      1.2.94 that way goes round the head, 5 mm off the skin (`S.through_tie(..., clearance=)`). A
      pigtail's lock that shows only below the ear starts a hand's width down the side of the head,
      and the straight way there ran through the skull. The head is the project's, or the one in
      Hair from Shapes > Head. On hair15 all 138 lines of a pigtail found a way round. A lock whose
      first point lies under the skin is joined straight from as near as the head lets the way come:
      that is a step down into the skin. `tie_kinks` (1.2.120) is meant to name such a curve when
      the step is sharp and further than five radii from the opening; that case was not tested.
      This holds for a line that begins at the tie. A line that follows a guide is come down to,
      see below.
    - **A line that begins part-way down its lock** (1.2.116). Its way from the opening used to be
      one span to where it begins, through whatever lay between: across the inside of a curved
      tail, or the air between a tail and its flick. Now it goes down the lock with a line that
      began before it. That line is its guide.
      - A line follows a guide when the guide begins nearer the tie and has run further, by its
        point nearest the line's beginning, than that point lies from the beginning, and further
        than the opening's width. The nearest such line is the guide. A guide can follow another
        line itself.
      - The way is the guide's course from the opening, shifted. The shift eases from the line's
        own place in the opening to its own beginning. It stays 5 mm off the head where the head
        stands in its way, and is otherwise exactly the guide's course and the shift (corrected
        in 1.2.120, next note: 1.2.116 to 1.2.119 also moved points the head was not in the way
        of).
      - Each line keeps its own root and its own place in the opening, exactly as before. Lines
        that begin together follow nobody and come out as before.
      - Leave Out Stubs with a tie measures these curves, so such a line's length is now the
        lock's length to its end.
      - Test: a tail that hooks through 150 degrees on a 12 cm radius, and a piece that begins
        110 degrees round it. The straight span to the piece lay over 4 cm from every line of the
        tail. The new way lies within 13 mm of its guide.
      - Checked on the hair15 lock of 15 lines, in background, with a sphere standing in for the
        head. Four lines begin 25.6 to 29.9 cm from the tie. Their ways lay up to 30 to 34 mm
        from the lock's other lines. Now they lie 2 to 9 mm from them. Their curves were 39 to
        41 cm long and are 41 to 48 cm (the lines from the tie: 40 to 50 cm). Leave Out Stubs
        at 0.8 kept all 15 before and after. Not run: the real head, the scene, growing the hair.
      - Not mended in 1.2.116: roots that meet under the tie. The lock's cross-section was taken
        where the last line begins. With a piece near the tip that is where the lines meet, and
        lines that meet there got roots in one spot: 14 of that lock's 105 pairs of roots lay under
        0.5 mm apart. Taking the cross-section where the lines from the tie begin was tried and was
        worse there (33 pairs): its traced lines begin in a few shared points beside the tie.
        1.2.159 mends it: see "Roots that meet under the tie" below.
    - **A way is kept off the head only where the head is** (1.2.120). 1.2.116 to 1.2.119 lifted a
      point of a way whenever it lay on the inner side of the nearest face of the head. Under the
      open edge of a bust every point is on the inner side of the face at the edge, however far
      below it. So the points of a way down a lock that hangs past the cut were all set on the
      rim, 5 mm off it, in about one spot, and the curve jumped back to the line's own first point:
      a hairpin, and two anchors a fraction of a millimetre apart. Grown, a squiggle standing out
      of the pigtail and a spike under its end. Rebuild every lock made with `tie=` on 1.2.116 to
      1.2.119 whose hair hangs lower than the head mesh is cut.
      - The head stands in the way of a point when the point is nearer its skin than the
        clearance, on either side of the skin, or when the straight move to the point goes in
        through the skin from its front (from the guide's point for a line that follows a guide,
        from the step before for a line from the tie). Nothing else is lifted: not a point far
        inside the head behind a mouth bag or an eye socket, and not a point that is nearly
        level with a face but stands clear of it (off a rim of an ear).
      - Past an open edge there is no skin. A point whose nearest skin is the open edge itself is
        left where it is, and within the clearance of the edge the lift falls off to nothing.
        So a line that begins below a bust's cut, where the head's own measure says "under the
        skin", is gone down to as it is: nothing is there. A head mesh with other open edges
        (open eye sockets, an open neck) is treated the same at each of them. Only a bust's cut
        was tested. A mouth bag, eye sockets and a full body follow from the same rule and were
        not run.
      - A line that follows a guide and begins under real skin, or nearer it than the clearance,
        is come down to: towards the line's first point the lift falls off, by half the run that
        is left at most. Its first point and the rest of the line stay where they were traced,
        under the skin: that part is for `S.rest` or for you.
      - Points of a way that land nearer each other than a quarter of the way's step are one
        point.
      - When the way down the lock still has a kink that its guide does not have (a doubled
        point, or a turn of more than 60 degrees that is over 15 degrees sharper than the guide's
        sharpest), it is not made. The line goes from the opening straight to its beginning, as
        every line did before 1.2.116, Leave Out Stubs measures that shorter curve, and
        `tie_straight` names it. The usual cause was a line whose first segment runs across the
        lock where it begins. Since 1.2.124 such a first point is left out as a hook, or the
        way is led up to the line along its run, before the straight way is tried.
      - Tests: a head on shoulders cut open under them, a pigtail of 8 lines that hangs 12 cm
        below the cut and two pieces that begin 3.5 and 5.5 cm below it. On 1.2.119 the two
        pieces' curves had steps of 0.01 and 0.03 mm and turns of 90 and 130 degrees. Now no
        step is under 1 mm, no turn below the tie is over 12 degrees, and with a clearance of
        12 mm the ways stand 12 mm off the shoulder where it is in the way. A piece 4 mm under
        the skin of a closed head is come down to without a turn over 35 degrees. A piece that
        runs across its lock goes straight and is named.
      - Checked on five hair15 pigtail locks that had the fault, in background Blender, on the
        real head and cap meshes and the traced lines as recorded from the scene (57 curves).
        On 1.2.119, per lock: the sharpest turn at an anchor of a way 97, 131, 164, 130 and 123
        degrees, the shortest step on a way 0.6, 0.2, 0.4, 1.2 and 0.4 mm. On 1.2.120: 53, 61,
        29, 21 and 35 degrees before the line's own first point and 47, 61, 32, 45 and 57 at
        it; shortest step 3.1, 3.3, 3.4, 1.3 and 2.9 mm. `tie_kinks` empty for all five; one
        curve of the fifth lock in `tie_straight`. The 61 degrees are a corner where a line
        from the tie meets its trace 34 mm from the opening, as since 1.2.105; two lines that
        follow it have the same corner.
      - The fifth lock rested on the collision proxy afterwards: on 1.2.119 the sharpest turn at
        an anchor was 123 degrees (four curves 103 to 104 at a doubled anchor). On 1.2.120 it is
        81 degrees on one curve and 63 or less on the others. The 81 is at the line's own fifth
        point, where Rest On Body's push meets the part it laid on the proxy (45 degrees there
        before the rest): Rest On Body made it, not the way. Not mended here.
      - Not run: the scene itself, `flow_group` on the sculpt (the traced lines were taken as
        recorded), growing the hair, any picture. Not mended in 1.2.120: the turn where a way
        that follows a guide meets a line whose first segment runs at an angle to the lock (up
        to 57 degrees above, under the 60 that goes straight). 1.2.124 mends it, next note.
    - **An S where the way from the tie meets its line** (1.2.124). A trace often begins with a
      step across its lock before it turns to run down it. Seen on hair15, on locks built with
      1.2.121: one lock's earliest kept line begins 8.7 cm from the tie with a first segment of
      9.4 mm that lies 51 degrees off its next. The way from the tie eased into that segment and
      the line turned back at its second point. The lock's six other lines begin lower and
      follow that curve down the lock, so all seven had the same S there, 100 to 122 degrees.
      On short pieces near a tip the way came down the lock as its guide runs, turned into the
      piece's first step and the piece turned back. No single turn was over 60 degrees, so
      `tie_kinks` was empty. The S is measured like this: the curve sampled every 4 mm, and
      over a window of 4 cm the turns between samples added up, less the turn from the
      window's first step to its last. An arc gives 0. 30 degrees out and 30 back give 60.
      Rebuild a lock made with `tie=` before 1.2.124 when lines of it begin further from the
      tie than five radii of its opening.
      - **A hook is left out of the curve.** A line's first point is a hook when its segment
        lies more than 22.5 degrees off the way the line runs on from the next point, read over
        one radius of the opening along the line. One or two first points can go, and only
        when the line does run on from the point after them. A line that is still off its run
        after two points curves there (a curl, a flick): it stays whole. The points that go
        take up at most 30 % of the line's length and at most two radii of the opening.
        Nothing is ever taken from a tip. The way from the tie then goes to the point after the
        hook. `info["tie_hooks"]` lists those curves. The rest of the line is exactly as traced.
      - Why 22.5 degrees: a first step that is left in turns the curve into it and back out,
        twice its angle as an S. With the 15 degrees a way may differ from its guide, that must
        stay under the 60 degrees of a kink.
      - **A line that begins within five radii of the opening stays as traced**, hook or not:
        there the lock turns out of the elastic, and its curve is made as before 1.2.124.
      - A way that follows no guide arrives along the line's first segment, as before. Where
        that segment lies more than 15 degrees off the line's run and was not left out, and the
        line runs on after it, the way arrives along the line's run over two radii from its
        first point: between the two.
      - A way that follows a guide arrived as its guide runs. Now, where the line begins
        running more than 15 degrees another way than its guide runs there, the way goes down
        the lock to a point two radii before the line's first point, on the line's run
        continued backwards, and then along that run into the line, the turn between rounded.
        Only for a line that begins further than seven radii from the tie. If that way has a
        kink, the way as before is taken, and failing that the straight one (`tie_straight`).
      - `tie_kinks` reads the S its own way, off the curve as made: the way the curve runs is
        read over one radius ahead of a place, at places a quarter of a radius apart, from five
        radii past the opening to two radii past the line's first point. For three places in
        a row no more than four radii apart, the middle one on the way or at the line's first
        point, the two turns are added and the turn from the first to the third taken off. Over
        60 degrees is listed. A curve that follows a guide is listed only when it also swings
        15 degrees more than its guide's curve does up to there: a bend the guide's traced line
        has is the lock's shape, and the guide is listed for its own.
      - A line's own S further down is not looked at and not changed: a traced line's course
        is the reference's.
      - Tests (made-up lines, a sphere for the head, an opening of 9 mm radius):
        - A lock whose two earliest lines are stubs and go at `stubs=.8`. Its earliest kept
          line begins 9 cm below the tie with a first segment of 9.4 mm, 55 degrees across the
          lock. Six more begin 13 to 20 cm below. The first point is left out
          (`hooks` [0]), every other traced point is in place, and no curve of the seven has an
          S over 20 degrees further than 5 cm from the tie. The curve as 1.2.123 made it scores
          over 60 by both measures, with no turn over 60.
        - A piece of six points that begins 25 cm below the tie, 5 mm beside one of a lock's
          eight lines, which begin 3 cm below it. With a first segment 45 or 30 degrees off straight
          down, the first point is left out and the S within 2 cm either side of the join is
          under 10 degrees. With 12 degrees the point stays and the S is under 30.
        - Lines that turn 10 or 35 degrees at every point from their first: no hook, and the
          curves are the ones 1.2.123 makes, to a micrometre.
        - Eight lines that begin within five radii of the opening, each with a first segment
          40 degrees off its next: nothing is left out, and the curves are the ones 1.2.123
          makes.
      - Every curve the older tests make through a tie is the same as on 1.2.123, but for ways
        that go round the test head: those differ by up to about 2 mm, as they do between two
        runs of 1.2.123 itself.
      - Checked on seven hair15 pigtail locks, in background Blender, on the real head and cap
        meshes and the traced lines as recorded from the scene (85 curves, an opening of
        11.2 mm radius). The largest S further than 5 cm from the tie, per lock, on 1.2.121 and
        now: 122 and 37, 79 and 36, 101 and 89, 82 and 66, 73 and 54, 61 and 45, 68 and 40
        degrees. Curves over 60: 21 before, 4 now. Those four score about the same on their
        traced lines alone, 64 to 89 degrees, 35 to 41 cm down three curves of one lock and inside
        the traced part of one hem piece of another: the reference's own bends, left as traced.
        Nine of the 85 lines lost one first point, a step of 7.6 to 10.2 mm lying 24 to 53
        degrees off its line's run. None lost two. `tie_kinks` and `tie_straight` empty for
        all seven. By `tie_kinks`' own measure the 1.2.121 curves score over 60 on nine curves
        (all seven of the first lock) and the new ones 29 at most.
      - The 23 of those lines that begin within five radii of the tie make the same curves as
        on 1.2.123, point for point. Of the 62 that begin further, 29 curves changed. A join
        beside the tie can score over 60 by the window measure (two of these did, up to 102):
        the lock turns out of the elastic there. That is by design, and `tie_kinks` does not
        look there.
      - Not run: the scene itself, `flow_group` on the sculpt (the traced lines were taken as
        recorded), growing the hair, any picture. Not tested: a hook of two points on hair15
        (none occurred), and a lock whose guide itself has a hook that its followers do not.
    - **Roots that meet under the tie** (1.2.159). Each line's place in the opening comes from one
      cross-section of the lock, scaled to fill 70 % of it (never enlarged), and its root is the
      cap's nearest point under that place. The section was taken where the last line begins.
      Three kinds of lock gave places, and so roots, in one spot:
      - a lock that tapers to its point, with a trace that begins beside the point: every line
        passed the tie within the point's width;
      - lines that begin together in one point beside the tie and fan out (traces that stop on one
        corner): the section had no width, and every place was the opening's middle;
      - traces that run together where the section is taken (merged lines): one place each pair.
      - **Where the section is taken now.** Where the lock there is narrower than half the widest it
        is between its first beginning and its last, it is taken back at the furthest place where it
        is still half as wide. A line that begins past there keeps its share of the section where it
        begins. A trace that begins where the lock has no width at all (on the point itself) takes a
        place between its neighbours in their order. Where the lines have yet to fan out (narrower
        than half the widest the lock gets within one opening's radius past there, or further until
        they come apart), it is taken on down the lock, at the nearest place that wide. A lock that
        is thin there still passes the tie thin.
      - **A gap.** `S.through_tie(lines, tie, cap, gap=, closed=)`, `flow_group(tie=)` (its
        `root_gap`: by default a quarter of `spacing`, measured on the lock and shrunk into the
        opening with the section; `root_gap=0` turns it off) and Curves to Hair Shapes > Hangs From
        Tie with Spread Roots set places nearer than the gap that far apart, along each sheet's
        order (round a closed lock's ring), the way the lines lie apart along the lock. Places with
        room stay. A ring whose round is shorter than its lines × the gap is first opened out about
        its middle, within 70 % of the opening. An open row's gap is at most its share of the
        opening's width. When the set-apart places reach past 70 %, every place is drawn in by one
        share.
      - **What moved is reported.** `report["section"]` (how far from the tie the section was
        taken) and `report["last"]` (how far the last line begins); they differ when it was taken
        back or on down. `report["apart"]` lists every line whose place moved after the section
        gave it: set apart, opened out with its ring or drawn in with the rest.
        `report["drawn_in"]` is that share (1.0: none). `flow_group` gives `tie_section` (the
        two distances), `tie_roots_moved` (how many places moved) and `tie_root_gap` (the least
        distance between neighbouring roots in a sheet's order). Curves to Hair Shapes counts them
        in "roots spread apart".
      - Unchanged: a lock whose section where the last line begins is wide enough and whose places
        have room makes the same curves, with a gap or without. Every traced line and every traced
        point is kept (but for a hook, 1.2.124): only the way from the root to the line moves.
      - Tested on made-up lines round a lock 3 cm across and 25 cm long, an opening 9 mm in
        radius, a ball for the head (`tests/tie.py`, closed walls, two segments a wall). Before is
        1.2.158; root edges are the converted mesh's against walls × segments.
        - Tapering to a point, a trace that begins on it (the point alone): every root in one
          spot and 0 of 24 root edges before. Now the section is taken 166 mm from the tie
          (the last line begins 283 mm from it), the places go round the ring in order, roots
          2.9 mm apart at least, 24 of 24.
        - Pairs of traces that run together from half way down, and a piece that begins near the
          tip: without a gap the pairs share a place (14 of 24 root edges). With a 1 mm gap every
          place is 1 mm or more from its neighbours, the roots 0.85 mm or more, 24 of 24. With
          4 mm the ring is drawn in by 0.977 and all 12 lines are listed.
        - Twelve lines that begin in one point, or within 0.01 mm of it, and fan out: the section
          is taken 3.8 mm further down, the places go round in order 0.36 to 0.56 mm from the
          middle, 24 of 24 (before: every place the opening's middle). With a 1 mm gap the ring
          opens out to 1 mm apart, all 12 listed, nothing drawn in.
        - A plain tapering lock, a straight one with a late piece and a plain ring: the same
          curves as before, with a 1 mm gap and without. `flow_group` on a plain lock with the
          default `root_gap` gives the same anchors as with `root_gap=0`.
      - What it does not do: without a gap a lock that is thin where its lines fan out keeps
        roots that close (0.18 mm in the fan above). A trace on a point with no width is placed by
        its order alone. Roots are the cap's nearest points under the places, so on a curved cap
        they can lie a little nearer than the gap. Not run: the scene, real traced locks, growing
        the hair, any picture.
    - **A tail cut into locks, and a lock traced from beside its tie** (1.2.164).
      - **Locks that end before the last line begins.** A tail cut into several locks, each traced
        to its own tip, goes through one tie in one call. The section was taken where the last line
        begins, and that is often past the short locks' tips. A line that had ended there gave its
        tip as its place, and the lines of a lock all end in one tip, so they shared one place and
        one root. On a traced tail of 12 locks (367 lines, a 1 mm gap, one ring) 312 roots lay
        within 0.3 mm of another root of their lock, and the ring was drawn in to 0.22. Now, where
        lines end before the last begins, the places are relayed along the tail
        (`ops_curves._tie_relay`):
        - The base section is where most lines are under way.
        - Every other line is read where it is. It takes its place from the six lines nearest it
          there that already have one, by the move, turn and scale that best lay those lines onto
          their places. That scale is kept within twice either way of the whole section's.
        - With a gap, a relayed tail's lines are set no further apart than half the room each has in
          the opening. Places of different rows (locks) that are still nearer than the gap are set
          apart in the opening's plane (`_tie_apart`).
        - A lock whose lines all run past where the last line begins is read in one section, as in
          1.2.159.
      - **`rows=`.** `S.through_tie(lines, tie, cap, gap=, closed=True, rows=)` takes the lines of
        each lock as lists of indices in order round it, every line once (otherwise ValueError).
        Without it every line is one row, and with `closed=True` one ring round the whole tail: its
        order then jumps from lock to lock. Pass the locks' rows when one call roots a tail cut into
        locks. `report["relayed"]` lists the lines read away from the base section. `flow_group`
        gives `tie_relayed` (how many).
      - **A lock traced from right beside its tie.** The way out of the opening turns for its line
        within two radii, and the ease into the trace only began past 2.5 radii. A plume traced from
        beside its elastic, its first points 0.8 to 3.9 radii from the opening, met its trace at 90
        to 153 degrees. `tie_kinks` did not list those joins, because it looked only past five
        radii. Now a line that begins within 3.5 radii of its place in the opening gets one curve
        from there (`_hermite`):
        - It leaves along the hole and arrives along the line's first step.
        - Of the candidates (straight leads and cubic handles), it is the one whose sharpest bend
          per length is least.
        - It stays clear of a mesh tie's band, with a quarter of the cord's radius to spare.
        - It is lifted over the head where the head is in its way.
        - It is sampled finer, down to a third of its step, until no step turns more than 20 degrees.
        - Between 2.5 and 3.5 radii it fades into the way as before, so neighbours either side of
          there have no step between them.
        - It is taken only where it turns less than the way as before.
        - Such a line follows no guide down the lock: that near the tie there is no lock to follow
          yet.
        - A way drawn taut over the head eases into its line over its last stretch the same way.
      - **Joins are now reported.** `tie_kinks` now reads every join, the way as it arrives against
        the line's first step, however near the tie. A join of more than 60 degrees is listed. On
        the bust test, lines that begin beside the head behind the tie's plane meet their traces at
        58 to 63 degrees. Earlier versions made the same curves and did not list them. No curve that turns
        less was found for them, so they stay and are listed.
      - **Unchanged.**
        - Every traced line and every traced point is kept (but for a hook, 1.2.124). No sample is
          taken out to smooth a join.
        - A lock whose lines all begin further than 3.5 radii from the opening, run past where the
          last begins and keep off the head is placed and led down as before.
        - The older tests pass. The bust test now expects its side-of-head joins listed, and the
          join test passes the tie's band to `_way` as `through_tie` does.
      - **Tested on made-up lines** (`tests/tie.py`).
        - Before is 1.2.161.
        - Three locks of 8 lines, 10, 16 and 24 cm long, with a piece near the longest one's tip.
          Before, the nearest roots in a lock were 0.0 and 0.07 mm apart. Now they are 1.3 mm or
          more, in order round each lock, with or without rows and a gap.
        - A plume of 8 lines whose first points lie 1.5 to 2.3 radii from the opening and run 70
          to 100 degrees off the hole. Before, the worst step turned 80 to 123 degrees and none was
          listed. Now the worst is 20 to 30 degrees, the joins are under 25, and every point is
          clear of the cord.
      - **Checked on recorded traces** (before: 1.2.161). These were the lines as Curves to Hair Shapes and
        `flow_group` pass them to `through_tie`, replayed in background Blender on the real cap and
        head. Root edges are the converted mesh's (closed walls, three segments).
        - A tail of 12 locks (367 lines, 1 mm gap): 0 roots within 0.3 mm of another in their
          lock, one ring or rows (before: 312 and 153). Median nearest root 0.51 mm. Nothing drawn
          in (before: 0.22 and 0.67). Root edges 3 × lines in every lock, before and now.
        - The other side's tail of 13 locks (308 lines): 0 with rows (before 137), 2 as one ring
          (before 279).
        - Two plumes (65 and 55 lines): sharp unlisted joins 63 and 43 before, 1 and 0 now. The one
          left is a 94-degree turn between the trace's own first samples, not at the join. It is the
          trace's, kept and not listed.
        - `through_tie` on the 367 lines took 5 s (7.8 s on 1.2.161).
      - **What it does not do.**
        - Without a gap, a relayed tail's lines that the trace itself runs together keep roots that
          close (248 of 367 within 0.3 mm). Leave `gap` (`root_gap`) on.
        - Rings can still cross within a lock where its traces cross.
        - A trace whose own first steps turn sharply is left as traced.
        - Missing root edges reported on a long lock were not reproduced. Every conversion above had
          all its root edges.
        - Not run: the scene, the rest stage, growing the hair, any picture.
    - **Keep every traced point through a tie** (1.2.168, from code only; off by default).
      - **What the default leaves out.** Routing through a tie takes traced points out of a curve in
        three places, without asking:
        - the points that lie inside the opening's radius (the way goes through there);
        - a hook, the first one or two points of a line that begins further than five radii from the
          tie (1.2.124);
        - in `flow_group`, a piece shorter than `min_length` that the cut at the tie leaves.
        With Keep All on a tail cut into locks, that was one or two first points on about one line in
        seven. The default is unchanged. What it leaves out is now reported.
      - **`keep_points=True`.** `S.through_tie(lines, tie, cap, ..., keep_points=True)` and
        `S.flow_group(mesh, name, tie=tie, keep_all=True, keep_points=True, ...)` keep every traced
        point and every traced line. Each curve ends in its whole line, point for point, its points
        inside the opening and a hook included. The places in the opening and the roots are the
        default's. Only the way from the opening to each line's first point changes. `flow_group`
        keeps a short piece left by the cut, and lists it in `tie_short` instead of leaving it out.
        `stubs` and `ends_short` measure the curves as they will be made. A `stubs` share still leaves
        out the lines it finds: that is asked for, so use `stubs=0` to keep every line.
      - **Doubled points.** A step of no length makes no curve. `flow_group` still merges points
        within 0.1 mm of the point before (`oc.DUP`), with or without `keep_points`, and counts them in
        `doubled`. `S.through_tie(keep_points=True)` refuses such a line with a ValueError naming it:
        dedupe the lines first. A curve's way from the tie is merged into its line's first point, and
        never the other way round, so the line stays exactly as given.
      - **`fill`** (`flow_group(tie=, fill=0.7)`) is now passed on to `through_tie`. It is the share of
        the opening the lock's cross-section fills, over 0 and at most 1 (otherwise ValueError).
        `tie_lengths` takes `fill` and `keep_points` too, so `stubs` measures the curves `flow_group`
        will make.
      - **What it reports.** `S.through_tie(report=)` keys:
        - `opening`: the lines with traced points inside the opening's radius.
        - `dropped`: `[(line, points left out), ...]`, empty with `keep_points`.
        - `hooks`: the lines that lost a hook, empty with `keep_points`.
        - `hooks_kept`: with `keep_points`, the lines whose hook stays.
        - `band`: the lines with a traced point in a mesh tie's band, with a quarter of the cord's
          radius round it.
        - `kinks`: as before, every join that turns more than 60 degrees.
        `flow_group` gives the same as curve indices: `tie_opening`, `tie_hooks`, `tie_hooks_kept`,
        `tie_band`, `tie_short`, `tie_kinks` and, since 1.2.178, `tie_eased`. It also gives these counts: `tie_points_dropped`
        (traced points the routing left out, 0 with `keep_points`), `tie_dropped` (short pieces left
        out after the cut) and `doubled`.
      - **What it does not do.** A kept hook, or a point that lies beside or on the band, is kept as
        traced and is not smoothed. Its join can be sharp. `tie_kinks` lists it when it turns more
        than 60 degrees, and `tie_band` lists a trace on the band. Since 1.2.178 the add-on can
        round the approach to the trace while preserving every traced point. See "Rounding sharp
        bends after a tie" below. Look at the curves still listed before growing
        them. Keep the default where they would grow as spikes. By hand: Curves to Hair Shapes > Hangs
        From Tie > Keep Every Traced Point (1.2.174, next note).
      - **Tested on made-up lines** (`tests/tie.py`, `test_keep_points`).
        - Lines with a hook of one point and of two: the default leaves out 1 and 2 points, and
          `dropped` and `hooks` say so. With `keep_points` every curve ends in its whole line with no
          doubled point, the roots and places are the default's, `hooks_kept` names both lines, and
          `tie_lengths` gives the curves' own lengths both ways.
        - A plume whose traces begin inside the opening, one of them with a two-point hook, and a line
          that begins on a mesh tie's cord. The default lists and leaves out the points inside the
          opening. With `keep_points` every curve is whole, and `band` names the line on the cord both
          ways.
        - `flow_group` with Keep All on 13 traced lines through a tie, closed walls. 8 hang beside the
          tie, 4 begin inside the opening and bend out of it, and 1 passes the opening and is cut there
          into 12 mm and the rest. Default: 19 curves, 5 points and one 12 mm piece left out, one hook.
          `keep_points`: 20 curves, nothing left out (`tie_short` 1, `tie_hooks_kept` 1). Every curve's
          tail equals the traced line, to 1e-6 m. `fill=0.35` keeps the places within 35 % of the
          opening. Both groups convert.
        - The older tie, flow, cap root and hidden tests pass unchanged.
        - Not run: the scene, real traced tails, the rest stage, growing the hair, any picture.
    - **Keep Every Traced Point and Opening Fill by hand** (1.2.174). Curves to Hair Shapes > Root End
      Hangs From Tie now shows both under Tie, and only there.
      - **Opening Fill** (0.7) is `fill`: the share of the opening the lock's cross-section fills.
        Lower draws the lock in from the band. 0.7 makes exactly the curves it made before.
      - **Keep Every Traced Point** (off) is `keep_points=True`. Each curve ends in its whole
        spline, point for point: the points inside the opening and a hook stay. A short piece left
        by the cut at the tie stays, as it always did here (this dialog has no Shortest Line). The
        roots and places in the opening are the default's.
      - **What it still changes.** Points within 0.1 mm of the point before are merged, since a
        step of no length makes no curve. A spline whose points all lie within 0.1 mm of its first
        is left out. Anchors is greyed out and not used. Leave Out Stubs still leaves out what it
        finds, and an INFO line in the panel says so while it is over 0: set it to 0 to keep every
        curve. Merge Roots is still yours to set.
      - **What it says.** With the option off: the traced points left out at the tie and on how
        many curves, pointing at the option. With it on: how many curves keep a hook, how many
        doubled points were merged. Both ways: curves with a traced point on a mesh tie's band, and
        pieces left out with no step. The count of sharp joins is as before; a kept hook's join is
        often one of them. Check those curves before growing.
      - **Tested on made-up lines** (`tests/tie.py`, `test_keep_points_operator`), through
        `bpy.ops` in background Blender. A closed lock of 7 lines, two with hooks of one and two
        points and one with a doubled point: off, 7 curves and "3 traced points on 2 curves left
        out". On, the same 7 roots, every curve ends in its spline, "2 keep a hook", "1 doubled
        point merged". A plume traced from inside the opening, with a line on the cord, a line
        cut at the tie into a 12 mm piece and the rest, and a 0.05 mm speck: 11 curves both ways,
        the band hit and the speck named both ways. Fill 0.35 keeps the places within 35 % of the
        opening. Anchors 6 with the option on gives the whole splines. Leave Out Stubs 0.8 still
        leaves curves out, and those it keeps are whole. The redo panel was drawn into a stand-in
        layout for its conditions.
      - With the option off, four made-up runs gave the same anchors as 1.2.173, number for number
        (a one-off script, not in the tests): two at the defaults, one with Leave Out Stubs 0.8 and
        Spread Roots, one with Anchors 12. Only the report has more in it. The tie, flow and panels
        tests pass.
      - Not tried by hand: the redo panel in a Blender window, real traced tails, the scene,
        growing the hair, any picture.
    - **Rounding sharp bends after a tie** (1.2.178). Turn on Keep Every Traced Point
      (`keep_points=True`) to preserve the whole trace. A line that starts partway down a lock
      follows a neighbour from the tie to the start of its own trace. A hook on that neighbour
      can introduce a sharp bend on every line that follows it.
      - The add-on tries to round each flagged bend, starting with the shortest stretch. It checks
        the result against the same angle and spacing limits, the tie's band and the head. It keeps
        the requested clearance from the head, or the existing distance if the curve was closer.
      - All traced samples, their order, the number of points, the root and the passage through
        the opening stay fixed. So do the next two opening radii along the line. On the remaining
        generated segment each point can move by at most half the opening radius. Unflagged lines
        and existing hair stay as they were. Run Curves to Hair Shapes, `flow_group` or
        `through_tie` on the original lines to apply the change.
      - In `flow_group`, read `tie_eased` for the curves that improved and `tie_kinks` for those
        that still need a look. In `through_tie` these are `report["eased"]` and `report["kinks"]`.
        The operator also reports how many bends it rounded.
      - A hook within the trace stays. A bend can also remain if the tie or head leaves too
        little room. Inspect the remaining curves before growing. The clearance test here samples
        the points. Use Check Through Head on the finished curves and walls as well.
      - Keep the original precision when saving traces for another run. Rounding a coordinate near
        a choice between two guides can change which one the line follows and how many points connect
        it to the tie. When comparing runs, verify the traced end of each line independently.
      - In `tests/tie.py`, `test_round_way` starts with a 75-degree hook and six lines following
        it. Only the hook remains flagged. The test also checks an unaffected second lock, a nearby
        obstacle, the default behaviour with the option off, and the reports from both interfaces.
    - A closed lock left with two lines gets one wall, a ribbon (1.2.94). Before, it got no wall and
      converted to nothing.
    - **Wide point spacing at a tie** (1.2.96). On long strokes the usual distance between points
      can exceed the width of the elastic. The way out now uses shorter steps through the turn,
      sized to the opening. This keeps a lock that drops beside the cord from cutting through it.
      The traced points beyond the opening stay in place. Check the exit from the side as well as
      from the front.
    - **A hard corner where the hanging lock first shows** (1.2.105). A trace can start on the
      far side of the tail and head straight down. The route from the elastic used to meet it
      from the side. Inspect the outside of the tail in profile. Through Tie now rounds the
      approach into the first traced segment where there is room (since 1.2.124 into the way the
      line runs on, where that first segment lies off it and the line begins further than five
      radii from the tie). It keeps the turn through the opening and every point of the trace
      outside it, but for a hook (1.2.124, above). A route drawn taut over skin stays put,
      as does a straight span where the rounded approach would run into the head. To update
      an existing trace, use Through Tie again on the original lines and reconvert that lock.
    - If a row bunches up in the elastic, compare the spacing of its neighbours through
      the opening. A cross-section taken at the next sample on each line could skip ahead
      by an entire stroke interval on one side. Since 1.2.105 the opening uses the point
      where each segment crosses the same radius from the tie. Sparse and dense samples
      of the same straight lock now pass through the same places.
    - Count the strands before growing a traced pigtail. Its locks have many lines, and every wall
      segment is a column of guides that Density doubles. Hanging Lock's Density 3 gave one lock of
      25 lines (two segments a wall) 14,400 strands in the viewport at the 10 % share, and a
      pigtail of 18 locks 86,000 strands and 5.2 million points there. With the rest of the hair
      that made 10 million points, and a 4 GB card stopped drawing (offscreen pictures came back
      black until Blender was restarted). With `density=0` and 40 points a strand the same pigtail
      shows 10,600 strands and 0.4 million points, and still reads full.
  - **Hair that runs into a shoulder** (1.2.95: **Rest On Body**). A lock traced off a reference with
    lower or narrower shoulders ends inside this head's, and long hair drawn straight down goes
    through them. Keep Out Of Head can only press such strands against the skin where they went in,
    which crumples them. Bring the shapes to rest on the body instead, then convert:
    `S.rest(["Tail L 1", "Tail L 2", ...])`. By hand: select the curves or their groups, then
    Object > Hair Shapes > **Rest On Body**.
    - **A curled end keeps its shape** (1.2.100: Push Out). Hair that only dips into the body is
      pushed out of it, the way the skin faces where the curve went in. The hair next to it bends
      along, a curl goes out whole, and the curve stays as long as it was. Before, every curve was
      laid along the skin from where it first touched, like a limp rope. hair15's curled pigtail
      ends, up to 37 mm inside the proxy, came out as a straight bundle that hung 4 cm below the
      lock, moved by up to 86 mm. Pushed, 101 of the left pigtail's 161 curves went out whole (bent
      by 16 degrees at most, moved up to 31 mm), 13 went out as far as 4 cm and had their ends laid
      from there, 20 were laid (they met the top of the shoulder end-on, 5 mm deep at most) and 27
      hung clear.
    - `push=` (Push Out, 4 cm) is how far a point may have to go. A lock that ends deeper in the
      body goes out that far, and its end is laid from there. With 6 cm, one lock of that pigtail
      moved 6 to 7 cm and stood apart from the rest. `push=0` lays everything. Hair that meets the
      skin end-on (drawn straight down through a shoulder) is always laid.
    - **Hair in a narrow gap between two skins stays in it** (1.2.101). Two curves of hair15's right
      pigtail pass behind the ear, 4.4 mm from the skull and 5.0 from the ear. That is a tenth of a
      millimetre nearer than a curve may stand (the 5 mm clearance counts from 4.5). Push Out took
      them off the skull, through the ear and out of its far side, 4.4 and 5.3 cm, and a curve of
      the lock beside them 2.6 cm. That lock grew a ladder of crosswise strands down the back of
      the pigtail: 19 strands with four or more turns sharper than 60 degrees. Now a push never
      leads on into skin, and above the shoulders those two locks move 2.3 mm at most. In a gap
      narrower than twice the clearance, hair lies half way between the two skins. Before, in a
      4 mm gap, a curve was lifted off one skin into the other and came out on the far side of it.
    - Since 1.2.97, `S.rest` reuses the preview grids of unrelated locks. Rebuilding a whole
      style after settling a few ends used to take longer than solving the contact. For separate
      locks on opposite shoulders, you can put both calls in one `with S.batch():` and convert
      after it. Keep the layers that should pile up together in the same `S.rest` call.
    - A curve can graze the body between anchors. Rest On Body can then add anchors that already
      clear the skin. Since 1.2.98 the menu saves this edit for undo and reopening, even with no
      movement. In the script report, check `added` as well as `moved` before skipping conversion.
    - A curve that is laid is followed from its root, like a strand let down. Where it meets the skin
      it runs on along it, 5 mm off (`clearance=`), the way its own end leads, else downhill, and it
      stays as long as it was. Past the body it hangs on as drawn. A root, and hair that lies on the
      head from its root, stays where it is. Rested a second time, nothing moves.
    - Curves that are laid pile up where they lie, as a rope let down on a table: the side it turns
      towards ends up on top. A curve lands on the curves that pass under it, higher by `stack` (0.6)
      of how far apart the two came down. `stack=0` lays every curve on the skin, a sheet. Lifting
      the curves that landed behind instead left them on a shelf in mid-air, 6 cm over the shoulder.
      Only the curves of one call pile on each other, so one call gets the groups that should lie
      as one heap. Curves that are only pushed don't depend on each other.
    - A pigtail of styled locks: rest each lock (group) in a call of its own, all of them inside
      one `with S.batch():`, and convert after it. hair15's right pigtail (10 locks, 153 curves)
      given in ONE call ended 18 curves elsewhere than lock by lock, by up to 39 mm, and one of
      them stood out of the bell. Lock by lock, both pigtails (28 locks) on the proxy and then on
      the head took 11 s.
    - Rest after rooting through a tie: `flow_group(tie=)` first, then `S.rest`. A short tip line
      that starts at the shoulder has no way down to it until it has its way from the tie.
    - **The walls between rested curves are brought out too** (1.2.117). Curves that each stand
      clear of the skin can have the wall between them run through the body. A wall is drawn
      straight from one curve to the other and bows by its bulge (on the body's side of a closed
      lock, towards the body). Two curves that lie apart on skin that curves between them, or either
      side of a corner of the body, have a chord through it. Grown, the strands between the two
      are under the skin there. Keep Out Of Head sets those under the head's skin back onto it,
      where they show as specks and streaks. Under a collision proxy nothing sets them back.
      - Observed on hair15 with 1.2.114 to 1.2.116: 27 pigtail locks, each rested on the proxy and
        then on the head. Every curve measured was clear, 4.6 mm or more off the skin, and
        `S.through_head` listed 11 stretches of wall in 6 locks under the head and 13 in 7 locks
        under the proxy, 2 to 31 mm long, up to 11.6 mm deep. All in the list `rest`, and resting
        again moved nothing. Some of those under the head may have hung under the bust's cut and
        not been in it: from 1.2.126 such a wall is not listed (section 7). They were not looked
        at again.
      - `S.rest` now judges every wall between two curves it took, after the curves, as
        `S.through_head(head=body)` does. Where a wall hangs and then runs under the skin, its two
        curves are lifted off the skin together, the way the skin faces at the wall's deepest
        point, by how deep that is and 1 mm more (a fifth of the clearance). The wall between
        them comes out by as much. The hair either side along the curves bends along, and each
        curve stays as long as it was. This is done up to four times.
      - **The bound is `push`.** No anchor is lifted further than `push` (4 cm) for a wall. The
        report's `walls_lift` says how far the furthest anchor was moved. Look at the lock when it
        is more than a few millimetres: the hair stands that much further off the skin there.
      - **Read the report, not only `moved`.** `walls` (looked at), `walls_mended` (brought out),
        `walls_left` (still under the skin) with `walls_deepest` (metres), `walls_lift` (metres) and
        `walls_root` (walls that go into the body on their way up from the root: not moved, that is
        for `S.place_sheet`). `walls_left == 0 and walls_root == 0`: no wall between these curves
        runs through that body. The report of `S.rest(body=proxy)` speaks of the proxy only.
      - **On a body with an open edge a wall is judged as Check Through Head judges it** (from
        1.2.126 for the walls it finds, from 1.2.127 for whether a lift is sound). A wall that
        hangs under a bust's cut, behind the faces there, is not in the body: it is not lifted.
        Up to 1.2.125 it was, and the lift could put the hair into the proxy. See "A cut bust
        needs a body under it" below.
      - **A wall that is left stays left.** A wall is left when `push` is not enough, or when
        lifting it would take one of its curves into skin, or nearer skin than a curve may lie,
        and neither curve can be brought over to the other's side either (1.2.121, the next
        note; before 1.2.121 every wall of the second kind was left). Running `S.rest` again
        does not mend it. Its two curves have to be changed by hand: the next note says how.
      - Why the curves of one lock lie apart, found on two of hair15's locks:
        - In a 51-curve lock, one curve ended 9 cm from the tips of both its neighbours as
          `flow_group` made it. The rest moved every curve by less than 1 cm, so they were as far
          apart afterwards. The two walls to that curve were 88 and 90 mm wide at their last row,
          and a wall bows by 0.15 of its width (`bulge`), 13 mm there.
        - In an 8-curve lock, the tips ended round the corner of a shoulder, 17 to 20 mm apart:
          some 7 and 10 mm inside its top, others 1 mm outside its side. The rest takes each out
          of the body its own nearest way. A tip inside the top met it end-on, was laid, and slid
          26 mm along the top the way its own end led. Its neighbour beside the arm was pushed 5
          mm sideways. Their tips were then 42 mm apart, and the wall between them crossed the
          corner 11.6 mm deep.
        - In the 51-curve lock, one more wall ran 1.7 mm deep through something thin at the side
          of the head, at the height of the ear. The skin nearest its two curves faces opposite
          ways, and each curve is 5 mm off it. Lifting that wall out would take one of the curves
          to 3.9 mm from the skin, so 1.2.117 to 1.2.120 leave it. 1.2.121 mends it: next note.
      - Tested on those two locks and a third, exported with the head and the proxy and rested
        in a new project in background Blender (proxy, then head), 1.2.116 against 1.2.117:
        - The 8-curve lock: 1 stretch (17.7 mm long, 11.6 mm deep) under each body before, none
          after. Two curves were lifted, by up to 17.0 mm, and their tips are 51 mm apart, further
          than before. The other six curves are where 1.2.116 put them.
        - The 51-curve lock: 5 stretches in 3 walls (up to 4.3 mm deep) before, 3 stretches in 1
          wall after, the one at the ear, 1.7 mm deep, reported as left by both calls. Three
          curves were lifted, by up to 4.6 mm in the call on the proxy and 4.3 mm in the call on
          the head; the farthest point is 8.4 mm from where 1.2.116 put it. The tips of the
          far-apart neighbours are 87 and 89 mm apart (89 and 90 before).
        - The third lock (15 curves) had no wall under either body and came out exactly as
          before.
        - Rested again, the 8-curve and the 15-curve lock did not move. In the 51-curve lock one
          curve of the wall at the ear moved 9 mm on the third call on the head. 1.2.116 does
          the same, and it was not looked into.
      - It costs time. Each round builds the lock's rows again. The 51-curve lock took 12 s for
        both calls where 1.2.116 took 6; the 8-curve lock 0.9 s (0.6), the 15-curve lock 1.4 s.
      - Tested on a made-up bust (`tests/rest.py`): two curves along the top of a shoulder, 4 cm to
        either side of its ridge, had the wall between them 5 mm under the ridge. It came out
        with the curves lifted less than 12 mm; with `push=0.002` it was left and reported. Two
        curves either side of a plate that stands 12 mm off the head (an ear) were not moved,
        and the wall was reported as left. (That verdict changed in 1.2.121: the curve behind
        the plate is brought over. With `push=0.01` nothing moves and the wall is left, as
        before.)
      - Not run in the scene. The other 24 pigtail locks of hair15 were not run, and no hair was
        grown or rendered from these results.
    - **A wall across something thin: one curve is brought over to the other's side** (1.2.121).
      A lock that hangs past an ear can have some curves in the groove behind the ear's flap and
      their neighbours outside it. Every curve stands clear, and the one wall that joins a curve
      behind the flap to a curve outside it crosses the flap. No lift off the skin mends that: it
      takes the curve in the groove into the flap. Grown, the strands in that wall are set back
      onto the ear by Keep Out Of Head: a dark speck on the ear. The same holds for a collar or
      a strap of a body mesh.
      - `S.rest` now mends it. For a wall that no lift brings out it looks, row by row of the
        wall, where the straight line between the two curves goes through skin. There the
        curve's point is set 1.15 x `clearance` (5.75 mm) off the skin that line goes in through
        on the other curve's side: the nearest place from which the other curve is seen. The
        hair above and below along the curve moves along, less by 0.3 of how far it runs from
        there, and the curve stays as long as it was.
      - The move is made only when it is sound: no moved anchor in skin or nearer skin than
        0.9 x `clearance` (unless it was that near before and comes no nearer), no step of the
        curve in through skin, no anchor further than `push` in all, and the curve not torn
        from its root (a stretch nearer the root than the move divided by 0.3 is not brought
        over). An anchor that ends up touching the thin part's edge at an end of the stretch is
        set off that too. So the stretch behind the thin part comes over whole, or the curve
        stays.
      - Of the wall's two curves the one that can be brought over is, and of two that can, the
        one with less far to go. A curve brought over stays over. The wall on its other side
        then crosses the thin part, and its next curve follows in the next round (up to 8 more
        rounds), until the lock passes the thin part on one side.
      - The report's `walls_over` lists the ids of the curves brought over, `walls_lift` how far
        the furthest anchor went (up to `push`, 4 cm), and those walls count in `walls_mended`.
        A move of centimetres changes the lock's outline at that height: look at it from the
        front. With a `push` smaller than the move the wall is left and reported, as before.
      - A lock with no such wall comes out exactly as on 1.2.120: nothing is brought over
        unless a wall was found under the skin and its lift was refused.
      - Test (`tests/rest.py`): a plate 4 mm thick standing 16 mm off the head, and a ring of
        five curves round its edge, two behind the plate, one outside, two beyond the edge.
        One wall ran through the plate. The curve 6 mm behind the plate was brought over,
        17.8 mm, and passes the plate 5 mm outside it; the other four stayed to the micrometre;
        nothing left through the plate; a second call moved nothing. Three curves all behind the
        plate were not touched.
      - Checked on the 51-curve hair15 lock above, exported with the head and the proxy, in
        background Blender (proxy, then head). 1.2.120: `walls_left` 1 after both calls, 1.7 mm
        deep, and again after a third and fourth call. 1.2.121, call on the proxy: `walls_over`
        5 curves, `walls_mended` 8, `walls_left` 0, `walls_lift` 19.7 mm. Call on the head:
        `walls_left` 0, lifts up to 4.2 mm. `S.through_head` then lists nothing against the head
        or the proxy, and a third and fourth call move nothing. The five curves went 18.0 to
        19.9 mm outwards from where 1.2.120 left them, one neighbour 1.6 mm, the others 0. They
        stand 4.5 to 5.5 mm off the head's skin, their sharpest turn at an anchor is 41 to 53
        degrees (41 to 47 before), and no curve changed length by more than 0.2 %. By hand the
        same lock was cured in the scene by moving the curves in the groove 20 to 24 mm
        sideways out of it and resting again, and pictures showed the speck gone; that was done
        once, on this lock.
      - The 8-curve and the 15-curve lock of the note above come out the same as on 1.2.120, to
        the micrometre.
      - It costs time when it acts: the call on the proxy took 20 s where 1.2.120 took 6.5 (each
        curve brought over is another round over the lock's rows). The other calls took as long
        as before.
      - Not run: the scene, the other pigtail locks, growing the hair, any picture of the result
        of 1.2.121. A real collar or strap was not tried, only the plate of the test. The
        landing can put the curve within a few millimetres of the neighbour it was brought to
        (1.4 mm in the test with two curves straight across a plate): the wall between them is
        then that narrow there.
      - **If `walls_left` is still not 0 with the default `push`:** find the wall
        (`S.through_head([lock], head=body)["rest"]`, entries with `"wall"` and `"between"`).
        Of its two curves take the one that runs between two skins (behind the flap). Move its
        anchors over the stretch where it does, sideways to about 6 mm outside the outermost
        skin at their height, with the move blended in and out over about 3 cm of curve above
        and below. Do the same for each further curve of the lock that runs behind the flap.
        Then `S.rest([lock], body=head)` again and read `walls_left`. This is the hand cure
        that was done once on hair15.
    - **Rest On Body and an ear: it clears a dip under the skin, when the clearance is smaller
      than the dip is deep** (1.2.118; the note of 1.2.114 said it does not clear an ear). It
      leaves a root, and hair that lies on the head from its root, where it is. A curve is
      followed only from where it first stands clear of the skin (0.9 of the clearance), or first
      dives deeper under it than the clearance. Hair that goes into an ear from its root, no
      deeper than the clearance, stays.
      - **It now sees a dip between two anchors without a `step`.** Rest On Body works on the line
        through a curve's anchors. A span got more anchors only when it was longer than 1.5 steps
        (15 mm), so a curve that ran into the skin between two anchors 9 mm apart was not seen.
        Now a span of any length gets three anchors when the sampled curve runs into the body
        within it and lies nearer the skin, or deeper under it, than both of the span's anchors
        by more than a quarter of the clearance. The two spans next to it get three as well.
        `step=0` still adds none. A curve that does not dip like that comes out as before.
      - Observed on hair15's short lock in front of an ear (8 curves of 3.7 cm, 4 or 5 anchors
        each, 9 to 10 mm apart): curves 0 and 1 ran 1.4 mm under the ear's front edge, 5 to 10 mm
        from their roots, between anchors that lay 0.3 and 0.5 mm over the skin (curve 1: 0.3
        over and 0.3 under). Run on that lock, exported with the head and rested in a new
        project in background Blender:
        - `S.rest([lock], body=head, clearance=0.001)`. 1.2.117: moved 0. 1.2.118: 18 anchors
          added, 3 curves moved, their lowest sample then 0.94 mm or more off the skin (it was
          1.4 mm under), tips moved 8.0, 4.3 and 0.4 mm. `S.through_head` listed 2 curves and 2
          walls before and nothing after. A second call moved nothing. `step=0.003`, which
          1.2.117 needed for it, adds 45 anchors and gives the same tips within 0.1 mm and the
          same lowest samples within 0.04 mm.
        - `clearance=0.002`: only curve 1 was cleared (6 anchors, tip moved 5.2 mm). Curve 0
          stayed 1.4 mm under the skin. Its dip is shallower than the clearance, and before it
          the curve never stood 1.8 mm off the skin, so it counts as hair lying on the head from
          its root. Curve 1 does stand that far off before its dip.
        - Default clearance (5 mm): all 8 curves moved, tips by 3.3 to 3.5 mm, and both dips
          stayed.
        - So for a dip that `S.through_head` lists near a root, call `S.rest` with a clearance
          smaller than its `deepest`, and check again.
      - Not run in the scene, and no hair was grown or rendered from these results.
      - Tested on made-up heads. `tests/rest.py`: a curve whose anchors stand 2 mm off the side
        of a ball, 1 cm apart, and that sags to less than 1.5 mm off it between two of them, gets 9
        anchors and is pushed clear with `clearance=0.002`; with `step=0` it stays. `tests/through.py`
        (a ball with a slab 2 mm off it): a curve that runs 0.8 mm inside the slab's near face
        from its root on is not moved with a 2 mm clearance.
      - Hair that lies in an ear from its root wants a longer Root Rise, not a rest: see Measure
        from Cap in section 4, and `S.through_head` in section 7.
    - Hair sags only onto skin that faces up. Off the end of a shoulder it hangs down; it doesn't
      cling round to the underside.
    - **A cut bust needs a body under it: Make Collision Proxy** (1.2.95). A bust ends under the
      shoulders, and hair that hangs past the end of one turns in under it, where the upper arm and
      the chest would be. On hair15 (a bust 28 cm across) the tips of 2 of a pigtail's 18 locks did,
      and `report()` counted 775 of their strands as inside the head, up to 51 mm deep.
      - **The order: rest on the proxy first, then on the bust.** Then check against both:
        `S.through_head(groups, head=proxy)` and `S.through_head(groups)`. Rest again on a body
        that still lists something, and check both again.
      - **Rest On Body on the bust leaves hair under the cut alone** (1.2.127). Hair is in the
        body only where it got there through the skin, or is under it from its root on: the rule
        of Check Through Head and `report()` (sections 2 and 7). Hair that only hangs past the
        cut, behind the faces there, is not pushed or laid, and no wall is lifted for it. The
        body under the cut is the proxy's to give.
        - Up to 1.2.126 each point was judged by itself, and the bust's openings were plugged 3 cm
          deep for every line. A line past a shoulder's end that turned in under the cut met the
          plug and was taken out of the hollow. A wall that hung under the cut was lifted.
        - Now the plug holds only hair that went in through the skin. A line that goes in through
          the shoulder's skin and runs on down past the cut has not come out. It is pushed or laid
          out of the shoulder it went in through, not into the hollow.
        - Still mended as before: a curve through a shoulder's skin, a lock end that dips into it,
          and a wall that crosses skin between two clear curves. A root under the skin still counts
          as in, as before.
        - A body with no open edge is judged as before.
        - **A changed test verdict.** In `tests/rest.py` a line runs past the shoulder's end, in
          under the cut and up into the hollow. 1.2.126 took it out of the hollow. 1.2.127 leaves
          it as drawn: it went in through no skin. Rest it on a proxy, which has no hollow.
        - Observed on one hair15 pigtail lock: a closed lock of 14 curves beside a shoulder, its
          last centimetres below the cut. It was rebuilt in background Blender from saved
          anchors, with the head and a hand-made proxy rebuilt from saved meshes.
          - It was rested on the proxy and then on the head. On the head, 1.2.125 lifted two
            curves for a wall that hung under the cut (moved 2, `walls_lift` 23.7 mm). The proxy
            then listed one curve and two walls, the deepest 6.0 mm. A second rest on the proxy
            cleared them. 1.2.127 moves nothing on the head, and the proxy stays clear.
          - The lock as made, rested on the proxy: the same report as 1.2.125 (moved 14) and the
            same anchors.
          - The lock as made, rested on the head alone: 1.2.125 moved 14 curves, with 3 walls
            left. 1.2.127 moves none: nothing of it went in through the head's skin. It ends in
            the proxy, which is the reason to rest on the proxy first.
        - Tested on made-up meshes (`tests/rest.py`, the bell of `tests/inside.py`, which flares
          out to an open edge):
          - A closed lock hangs beside the bell and ends below the edge, with the wall between two
            curves 15 mm behind the faces at the edge, 0, 3 and 8 mm in from it. Nothing is moved
            and no wall is lifted. 1.2.125 lifted two curves for that wall, up to 12.9 mm.
          - The same lock moved in through the wall above the edge: 2 curves moved, 1 wall
            mended, and then clear.
          - A lock end that dips 5 mm into the wall above the edge is taken out and stands clear.
          - A curve in through the wall and on down past the edge is laid out of it, as long as
            it was.
          - The bell with `S.collision_proxy()` under it: rested on the proxy and then on the
            bell, the lock clears both, and the second rest changes nothing.
        - Cost, 98 curves in 7 closed locks: on a closed ball of 8,192 faces, 8.7 to 8.9 s where
          1.2.125 took 8.3 to 8.6 s, with the same result to the anchor. The same number of
          nearest-face queries were made. On hair15's head (23,860 triangles, open) 5.2 to 5.8 s
          where 1.2.125 took 14 to 19 s: it moved 0 to 20 curves where 1.2.125 moved 74 to 98.
        - Not run: the scene itself, the other pigtail locks, any hair grown or rendered from
          these results. A proxy with real arms or a chest was not tried.
      - That count was of 1.2.95. From 1.2.122 `report()` does not count hair that turned in
        under the cut as inside the head: it went through no skin (section 2). `inside` 0 does
        not show that this hair is fine. Look at it from below.
      - `report()` can count against the proxy: `hs.report(hair, head, cap=cap, avoid=[proxy])`
        (`avoid` takes a list of objects as well as a collection). Tried with one hair15 strand
        and a proxy, both rebuilt from saved points: the strand, all of it outside the proxy,
        was not counted. Of 2,000 copies of it moved up to 3 mm, the check's test counted 358.
        A count of rays found 359 with a point in the proxy more than 0.5 mm from its skin,
        those 358 among them. Not run on a whole hairdo. The proxy's skin is not the head's
        (on hair15 within 0.8 mm of it at 5 degrees), and what the check counts against a
        proxy on the head itself was not looked at.
      - **A count against a stand-in made with a version before 1.2.133 is not to be trusted.**
        Up to 1.2.132, `report()` and `coverage()` asked a mesh Blender had evaluated through
        `BVHTree.FromObject`. That answers with the normal of the triangle the nearest point lies
        on, not the normal of the face. Blender cuts a face of many sides into triangles on the
        face's plane. Where a bent face, seen square on to that plane, crosses itself, some of the
        triangles face against the face. A point whose nearest point is on one of them reads as
        behind the skin, however far out in the air it is.
        - A stand-in decimated by hand has such faces. hair15's has 3,542 faces, 1,181 of them
          with five or more sides (up to 26). 21 of its 8,391 triangles face against their face,
          in 12 faces.
        - Reported from the scene on 1.2.121, not run here: one-point counts against that
          stand-in called 51,193 of the pigtails' 99,360 strands "in the body", up to 63 mm deep,
          whole locks that hang 4 to 7 cm clear of the neck. With the faces' normals the same
          count gave 7 strands, 1.6 mm at most.
        - The answer also depended on whether Blender had evaluated the stand-in. A hidden one
          (disabled in viewports, or in an excluded collection) was read from its own mesh, with
          the faces' normals.
        - From 1.2.122, on a stand-in with an open edge, `report()` asks for a face crossed. Hair
          that hangs clear crosses none, so the fault showed less. But a crossing's front or back
          was read off the triangle too.
        - From 1.2.133 every tree the add-on makes of a mesh answers with the face's own normal,
          whether the mesh is shown or hidden. That covers `report()` and `coverage()`, Check
          Through Head with `head=`, Rest On Body's body, the hair cap's nearest point,
          `on_surface()` and `baby_hair()`.
        - Measured on that stand-in, rebuilt in background Blender from saved points. Of 20,000
          random points round the head, 4,686 are inside by a count of rays. Judged by the nearest
          face alone, 1.2.127 shown called 194 outside points inside and 7 inside points outside.
          Hidden, it called 0 and 0. 1.2.133 calls 0 and 0, shown or hidden. Rest On Body's test
          against the stand-in's own faces called 11 and 12 before, and 0 and 1 now. The 1 lies at
          a bent face, where the count of rays itself depends on which triangles are taken.
        - Cost: a tree of a 500,000-face mesh takes 0.47 s to make, where `FromObject` took 0.28 s.
          A tree of hair15's head takes 0.01 s. `report()` of 20,000 strands against hair15's
          head, with the stand-in in `avoid`, took 3.7 to 4.9 s on 1.2.127 and 3.7 to 4.3 s on
          1.2.133, with the same answer. Against the 500,000-face mesh it took 23 to 31 s on
          1.2.127 and 24 to 28 s on 1.2.133: the runs varied more than the versions did.
          `coverage()` changes only where it makes a tree of a mesh among the hair (a strip).
        - Still the triangle's normal: Blender's own `closest_point_on_mesh` and `ray_cast` on a
          shown object, which the tie tools and the flow use for the nearest point. The project's
          head, as the add-on keeps it, is in triangles; hair15's head is all triangles, so it does
          not matter there.
        - Tested on a made-up mesh (`tests/inside.py`). A prism has a bent comb of twelve sides
          on top, its corners up to 7 mm off its plane, and one of its triangles faces against it.
          The test asserts that it does. A strand that comes down to 1 mm over that triangle and
          goes back up is not inside. That holds for the mesh as the head and as a mesh in
          `avoid`, closed and open at the bottom, shown and hidden, moved and turned. 1.2.127
          counted it 9.1 mm deep when shown. A strand down through the comb into the prism is
          inside.
        - Not run: the scene, the whole hairdo against the stand-in.
      `proxy = S.collision_proxy()` (Object > Hair Shapes > **Make Collision Proxy**) makes the
      stand-in, then `S.rest(groups, body=proxy)` (by hand: its name in the **Body** field). On
      hair15, with a proxy made by hand the same way: 44 of 161 curves moved, nothing above the jaw,
      a second call moved none, and `report()` found 0 strands inside in all 18 locks. The tool's
      own proxy would have moved 3 more curves. Hair that reaches the shoulder lies on it; hair past
      its end hangs straight down beside the body, to its full length.
    - The proxy is a copy of the head, a mesh of its own, so the head is not changed. Its seams are
      welded, faces within 5 degrees of each other are made one (`angle=`, Simplify; Decimate's
      Planar), and its open bottom edge is continued straight down to the floor (`floor=`, world Z).
      The same by hand: duplicate the head, Decimate as low as the silhouette allows, apply, extrude
      the bottom edge, scale it flat in Z and move it to the floor. It is shown as wire and left out
      of renders. It is an ordinary mesh: widen it for the arms or give it a chest, and hair rests on
      what it is then. It can stay hidden or disabled in the viewport; Rest On Body still reads it.
    - Make Collision Proxy's own result has no triangle that faces against its face. It was tried
      on hair15's head, rebuilt from saved points in background Blender. The result has 6,596
      faces, 1,586 of them with five or more sides (up to 31), cut into 14,951 triangles, and none
      faces against its face. A stand-in decimated by hand can have such triangles (21 on
      hair15's), and so can one edited by hand afterwards. Up to 1.2.132 a count against it was
      wrong there: see "A count against a stand-in made with a version before 1.2.133" above.
    - Since 1.2.100 that also holds in a file opened with the proxy, the cap or a tie disabled in
      viewports, or in a collection that is excluded from the view layer. Blender 5.3.1 does not
      evaluate such an object until it is shown once: its `matrix_world` is identity and
      `closest_point_on_mesh` raises "has no evaluated mesh data". Rest On Body, Make Collision
      Proxy, the tie tools, the flow and the checks of roots against a cap now read the mesh itself
      then (without its modifiers), placed from its own and its parents' saved transforms. An
      object with only its eye off, or in a collection hidden in the view layer, was evaluated as
      usual.
    - Simplify by the size of the faces. hair15's head (23,860 triangles) came to 6,578 faces at 5
      degrees with the skin within 0.8 mm, and to 2,595 faces at 10 degrees within 1.8 mm, in 0.2 s.
      A coarse bust with 2 cm faces stayed within 1.5 mm at 5 degrees but moved 5.9 mm at 10. Hair
      lies 5 mm off the proxy, so keep it within a millimetre or two of the skin.
    - Weld before decimating by hand. hair15's head has 254 doubled vertices along its seams, and a
      proxy decimated without welding opened into 10 cracks along them. Rest On Body counts vertices
      that coincide as one. Up to 1.2.126 it plugged every opening 3 cm deep behind the skin, so hair
      rested on that cracked proxy as well. From 1.2.127 a crack is an open edge like a cut: hair
      that gets behind the faces through it went in through no skin, and is left there. The checks
      and `report()` judge it the same way. This was not tried on a cracked proxy. The tool's own
      proxy has one open edge, the ring on the floor.
    - `body=` takes any mesh. When the hair will sit on a full body, rest it on that body.
    - A curve drawn with few anchors gets one every centimetre from where it first meets the body
      (`step=`, Anchor Step; 0 adds none), so it can follow the skin between them. A span the
      curve dips into the body within gets three, however short it is (1.2.118, see the ear above).
    - It is no physics bake: where the hair hangs free it keeps the shape it was drawn in.
  - On hair2's bust (2 million faces, 4k colour map) the whole hair took about 70 s, a fringe box about
    30 s. The image and the hair mask are kept between calls on the same mesh.
  - The ideas come from vibegameengine/mesh-2-hair (MIT): streaks read from the texture's structure
    tensor, grooves from how the normal turns, and locks seeded from the tips. Our version is our own code.

**Write the reading as a table, one row per section:**

| Section | Roots (in head landmarks) | Path | End | Relation to obstacles | Read from |
|---|---|---|---|---|---|
| e.g. side lock, left | front hairline, 3–4 cm left of the part, behind the bangs' corner | down past the temple, in front of the ear | collarbone | in front of the ear; starts in front of the horn | front, left 45, left |

Check every row against every view before blocking out. A row you can't confirm in some view is a
guess: say so, and take the most direct reading.

From the references, list the sections and the big shapes each one needs:
- **Bangs:** 3–6 tubes side by side, each 1.5–3 cm wide, ending on the measured bang line.
  - How thick they look comes from how far back they're rooted. Heavy, blunt bangs take a triangle of
    scalp reaching 6–9 cm back from the hairline; wispy ones only 2–3 cm.
  - Look at their ends in the reference: a blunt cut, points, or gaps between clumps, and how long
    the corners are next to the face.
  - A blunt fringe is one sheet: every bang ends on the same line, the outer ones included, and every
    bang sits at the same height off the scalp, so their faces make one smooth surface from the
    parting to the hem. Each one fans out from the parting like a wedge. Neighbours may lap, one
    tucked under the other's edge, but their faces sit flush. A bang that stands proud of its
    neighbours, or sinks below them, splits the strands into separate clumps with lines between.
  - Take the fringe's side outline from the side references, laid onto this head by its face. A
    heavy fringe is domed: it rises from the parting and bulges off the forehead in a round arc
    before dropping to the hem, so it doesn't hug the forehead flat.
  - Take where it ends at the sides from the side and 45° references. A fringe that reaches the
    outer corners of the eyes wraps round the head there, so its outer bangs curve back with the
    skull.
  - A line that's straight from the front isn't one height on the head. The outer bangs sit
    further back round the forehead, so if they end as low as the middle ones, the corners look
    higher from the front, and skin shows between the fringe and the side hair. Make the bangs
    longer towards the corners. On a hime fringe that's about 1 cm longer at the corners, easing in
    from the outer corners of the eyes. The bangs' corners then meet the side locks. Check it in
    the front view.
- **Side locks:** one or two tubes each side, rooted with the bangs (see above). Where the references
  show one narrow lock framing the face, make one: measure its width, where it hangs in front of the
  ear, and its curve from the side, 45° and front references. A second lock rooted further back
  (under a horn, say) is usually hair that belongs to the sides, not another side lock.
  - Where the references show several thin locks, keep one band from the parting over the scalp,
    and split it into the locks below the temple.
  - The hair on top hides the root in most pictures. That doesn't make the root lower: never move
    a side lock's root out to the temple to match what shows.
- **The top and back:** for a centre part, 4–8 tubes per side, 2–5 cm wide, fanned from the part line
  to where they're gathered.
- **Long hair hanging down the back:** straight hair falls in a straight line from where it leaves
  the head. From the side, no belly behind the shoulders and no tips bending in to follow the neck
  or back; where the body is in the way, the hair rests on it and goes on straight. From the back,
  the sheet keeps nearly parallel sides, not a point. Check each guide from the side.
- **Ties, braids and loose tails:** a braid is three strand tubes, each as wide as one real plait.
  A tail or plume that hangs from a tie is its own closed lock, rooted on the scalp through the
  tie (Hangs From Tie, 1.2.92). The scalp sections end inside the tie.
- **A crown of braids:** it's braids and nothing else.
  - Size and space the braid rings from the references, so that together they cover the scalp.
  - Close any gap by moving or widening the braids. Don't fill it with base shapes under them: those
    show between the plaits as a bald dome.
  - A crown that wraps round is one piece: each ring goes all the way round its centre, not a left
    half and a right half meeting in the middle. Build the paths with `hs.scalp_ring` (one per ring,
    the same centre, radii about 1.4 × the braid's `width` apart) or `hs.scalp_spiral` (one braid wound
    outwards), and they lie edge to edge on the scalp with nothing between them.
  - A braid that comes out of the crown's centre lies over the rings. It doesn't split them. That
    only works where the crown is woven like the reference's, with the braid part of the weave.
    Over plain rings it looks pasted on: root it under the crown's lower edge instead, hidden by
    the outer ring, and hang it from there.
  - Under a crown there's only scalp. Plain hair from the front and sides tucks under its outer edge
    for a centimetre or two and stops there. Hair running on under the rings lifts them (and `stack`
    lifts them further) into a bun that bulges off the head, where the reference's crown hugs the
    skull: its silhouette is the head's own shape plus one braid's thickness.
- **A bun:** a few thick tubes wound round it. A braided bun is one fat braid wound about twice round
  a ball, its end tucked in. A twisted bun is a rope of four strands wound the same way, its hair swirling into
  the middle (`hs.bun`, or **Bun** in the panel).

A whole head is typically 15–40 tubes, not hundreds. Fix the part line, the bang cut line and the
gather points first; they read most.

**Detail comes from the modifiers, not from more tubes.** Don't model each clump, gap, flyaway or
stray as its own tube or strand. Clump, trim, frizz, noise, curl, `strays()` and `baby_hair()` make
them, inside and around your big shapes, and you tune them on the modifiers.

Give a detail its own tube only when it's an odd shape those can't make and the reference clearly
shows it:
- a single lock flicking away from the rest;
- a curl that leaves its section;
- a loop over a tie.

Then put the sections in layers, from the scalp out. Hair lies like shingles: hair from higher on
the head lies over hair from lower down.
- The nape is under the back.
- The hair around the ears is under the hair coming down from the crown.
- The sides are under the bangs' outer corners.
- Face-framing side locks are the outermost layer beside the face. Hair swept back from the temples
  runs behind them, never over them. It starts flat under the side locks and comes out from behind
  their back edge. Check this in a close render of the temple, because strands that cross over the
  locks there are easy to miss in a whole-head view. Where they pass the bangs' outer edge at the temples, they lie
  on it and on the scalp in one even curve: the same small distance off the skin and the same
  thickness all the way, with no kink or step outward. A kink there leaves a dark gap that shows in
  the strands as a split between the side hair and the bangs.
- What the references show uncovered stays uncovered: ears, the neck, the forehead under a gap in
  the bangs.
- **Hair and the ears:** hair never goes into an ear. Where it runs round the ear is the hairstyle's choice, so take
  it from the references for each section: behind the ear, above it, in front of it or lying over it. Don't push
  all hair behind the ear.
- A braid is solid, like a horn. Don't let it pass through another section. Decide from the views
  which one lies on top where they meet, and route the braid over or under with clearance. `stack`
  leaves braids out, so check each braid yourself, in renders from the front, the side and above.
- A hanging braid is heavy. It falls close to the body from its root and never swings wide to
  dodge other hair. Clear what it meets by a few millimetres, passing under or over it.
- Take a hanging braid's root and route from the side view first: where it comes out (often from
  under a crown wrap, behind and above the ear), then down close behind the jaw and along the neck.
  A braid rooted low behind the ear and swung forward over the shoulder is a common miss. Check the
  front view too, for how wide it hangs beside the face.
- Hair parts round anything that comes up through it (a horn, an ornament's pin) only by its own
  radius, as a small local parting. The hair keeps its path past the obstacle; no shape curls round it.

Where two sections meet, they share the border:
- Their edge locks overlap by 30–50% and run the same way there.
- The upper one covers the seam.
- The bangs' outer locks start where the side hair starts and turn the way it goes, so the bangs and
  the sides read as one mass of hair, not a block set in front of it.
- Sections built side by side at the same height, instead of one over the other, cross through each
  other. Their strands then interleave at an angle and read as a scribbled seam.

Give each section its own collection inside `HairShapes`, so it can be layered, checked and
converted on its own.

## 4. Block it out
Build all of this in one collection, `HairShapes`.
- `hs.lock(name, points, radii)`: points run root to tip and are smoothed. radii is one value,
  (root, tip), (root, mid, tip) or one per point.
  - The radius is half the width of the big shape it stands for: usually 8–25 mm, not a few mm.
  - Taper gently, to about a third of the width at the tip. The ragged ends come from `trim`, not
    from pinching the tube to a point.
  - The root point sits 1–2 mm inside the scalp.
- `hs.on_surface(points, head, lift)`: for the stretch of a lock that lies on the head.
  - `lift` must be at least the lock's radius there, or the tube, and so its hair, sinks into the head.
- `hs.braid(name, points, width, turns, tail=[...], tail_locks=8, up=face)`: three strands woven
  along the path, for a three-strand braid.
  - `width=(top, bottom)`: real braids narrow towards the end, often to about 60%. The plaits shrink with it.
  - `up`: the direction the braid's flat face looks, roughly towards the camera that sees it.
  - With `tail`, the strands carry on through the bottom elastic into a loose tail that flares,
    then closes to a tapered brush. Each strand's share ends at its own length (`tail_stagger`),
    and `tail_locks` adds thin locks of their own length and lean, so the tip is uneven, not cut.
  - It returns the three strands, then the tail locks. Move the tail locks to their own
    collection when the tail gets its own material or settings.
  - `up` can be a function of the point. A braid that winds round something (a bun, a crown) needs
    one, so its flat face turns with the surface and stays outwards.
  - What makes it read as a braid (tested against a sculpted braided bun, in Workbench and Cycles):
    - Fat strands pressed into each other, as in a real or sculpted braid: `strand_radius` 0.40 and
      `depth` 0.45 (the defaults). The creases are where the strands meet, and each crossing is plainly
      over and under.
    - Thin strands that never touch (0.235) read as cords tied in a knot, with gaps between them.
      A shallow weave (`depth` 0.22) merges the crossings, and the braid reads as a twisted rope.
    - One weave cycle per 5 widths of length (`turns` = length / (5 × width)). At 8 widths the plaits
      stretch into a rope; at 2.4 they're small and busy.
    - The braid is then 1.8 × width across, and its plaits stand 0.85 × width off the path each side.
  - In the panel: **Braid along Curve** (Braids and Buns box) braids the active curve, from its first point to its
    last, with a tail, as a new section with live strands. **Live Braid along Curve** makes the same braid but keeps
    it on the curve, so it follows when the curve's points move (Live hanging braids, below).
  - Its strands: about 28 guides round each fat strand with 90 children each, clump 0.5, spread 1.2 mm.
    16 guides with clump 0.6 came out stringy, like yarn. Clump 0.3 with a 2 mm spread blurred the
    creases between the plaits. 45 children left each plait's rim see-through in Cycles (the backdrop
    showed between the strands, so a bun lit from behind read as glass).
- `hs.bun(name, base, axis, radius, turns, width=(top, end), lift, start, squash, clockwise, root=cap, rope, low, gather)`:
  a braided bun, a braid wound into a ball with its plaits facing out all the way round; with `rope`, a twisted
  bun (below).
  - `base` is the middle of the bun's footprint on the scalp. `axis` is the way the bun stands out.
    `lift` is the gathered hair between the scalp and the ball. `squash` is the ball's depth along the
    axis as a share of its radius: buns are wider than deep.
  - The braid starts in the middle of the footprint, runs out under the ball and spirals up to the top.
    Its roots are hidden under the coils, never beside the ball.
  - `low` (Underside in the panel, default 160 degrees): the coil winds that far under the ball, and with
    `root` the coils against the head are pressed onto it, so the bun sits flush. The old 125 left the side
    against the head open: a bun standing out sideways showed its hollow inside from the front.
  - `gather` (Gathered hair in the panel: a distance and a side, as Start): locks lying on the scalp from that
    spot in under the ball, so the bun's hair visibly grows from the scalp beside it. Only where no section of
    the user's carries that hair: on the hime a section already ran from above the ear to the bun, and the
    gathered locks lay over it and over the ear ("the blue area is there for a reason").
  - Measure a reference bun's outside: how far it reaches sideways and how far out its top is. Rays
    down the bun's axis at a few distances off it give its profile. A measured sculpted bun was a
    squat dome, not a ball.
  - The braid makes the bun bigger than its path: its plaits stand about 0.85 × width off it (see
    `hs.braid`). Take that off the measured outside to get `radius`, `squash` and `lift`.
  - A fat braid wound about twice round reads like a real bun. A thin one wound many times reads as
    knitting. The sculpted reference bun's plaits were 2.5 to 3 cm long: width 2.2 cm at the start and
    1.65 cm at the end, round a ball of radius 3 cm, gave a bun about 8 cm across that matched it.
  - A bun's plaits are long, stretched along the coil: one weave cycle per 6.5 widths (`plait`) and
    `depth` 0.40 by default. At 5 widths they were short round lumps, and from a few steps away the bun
    read as a bunch of grapes. At 8 the coil starts to read as rope.
  - `turns` defaults to as many as fit, with the coils `press` (0.75) × the braid's width apart. They
    press into each other, as the strands do.
  - The end tucks into the ball past the top (`tuck`), as a real bun's end is pinned under. With no
    tuck, a cut end shows on top.
  - Left and right buns are mirror images: the same `start`, opposite `clockwise`.
  - Comb the hair that goes into the bun to its footprint, under the ball, not to the ball's surface.
  - A twisted bun (`rope=4`, or Style: Twisted): the strands twist round each other into one rope, wound round
    the ball the same way. From the side its hair swirls into the middle, from behind the coil shows soft loops.
    Tested against a reference's messy twisted buns (hair2, Cycles):
    - Four strands read as one twisted rope. Two read as cords knotted round each other (a pretzel), three as
      plump segments like a braid's (a pineapple), five or more as a smooth swirl like a cinnamon roll, with no
      loops from behind.
    - The defaults: `strand_radius` 0.5, so each strand presses into its neighbours and fills the middle; `depth`
      0.5 (round); one twist per 6 widths (`plait`); the coils 0.6 of the rope's width apart (`press`). Round a
      clockwise bun the rope twists the other way too, so a pair are mirror images.
    - A thinner rope with more turns (widths 1.6 to 1.2 cm) turned the front and back views into a woven basket of
      small segments. The default widths (2.2 to 1.65 cm) with about two turns matched.
    - Its hair is what makes it messy. Clumps children (even at spread 2 mm, clump 0.3) left the rope's strands
      as neat combed cords. Layers children (wander 6 mm, clumps 7 mm at 0.5) with frizz 0.8 mm gave the
      reference's soft, wavy loops in a Cycles render, but on the head the user found them "wayyy too frizzy".
      Wander 3 mm with frizz 0.2 mm keeps the loops and reads as combed hair.
  - Place a bun from the pictures by its middle, not its base. The reference's bun sat where the skull curves
    away, so the scalp's normal under it tilted it 22° back and it stuck out 1.5 cm too far in the back view.
    It faced the side camera: its swirl's middle was near the middle of the bun in the side picture.
    Aiming it from the scalp under a retopo's middle tilted it 20° back the same way ("rotated wrong"): give it
    the side camera's way (axis ±X) with Stands out: Towards you.
  - Its size from the pictures: the side picture (face-on) gives its height and width: radius + the rope's
    width = half of it. The front and back pictures give how far out it reaches: radius x depth + the end width
    past its centre. Its centre's distance from the scalp is lift + radius x depth: raise the lift as you lower
    the depth, and it keeps its place. The reference's twisted buns: radius 3.6 cm, depth 0.79, lift 2.15 cm.
    Its front and back pictures disagreed by about a centimetre on how far out the buns reach (the reference
    mesh sided with the back): take the middle.
  - In the panel: **Braided Bun** (Bun before 1.2.135), then click the middle of the bun in a reference picture
    that shows it from the side (Click: Its middle). Its centre lands on that line of sight, as far off the scalp
    as the ball needs.
    Click: Its base instead clicks the scalp where it sits. Stands out: From the scalp, Towards you (for a bun
    the picture shows face-on) or Along the 3D cursor's Z. Both sides adds its mirror image, as its own section.
    From a script it goes to the 3D cursor. Turns 0 means as many as fit.
  - To place a bun again later, **Delete Section** (5 Style) lists the sections: pick Bun, then Bun
    mirror. Each goes with its shapes and its hair (`Hair Bun`, which sits under the head in the Outliner, not
    in the section). A drawn section (a Hair Shapes group, listed as "(drawn)") goes as Delete Group does
    (1.2.130): out of the project with its walls, meshes and strands, so it does not come back on the next
    change or after a reload (`tests/project.py`).
- **Buns from any shape** (1.2.135): a bun as a mesh you model, with the hair running over it from its root opening
  to its tips. `hs.bun` and the **Bun** button (now **Braided Bun**) stay as they were, with the same output.
  - By hand: 3 Draw: Braids, Buns, Cards > **Add Bun**, pick a preset, then click the bun's middle in a side
    picture (or Click: Its base), as for Bun. Presets: **Ball** (today's ball on a short neck), **Funnel** (a narrow
    neck flaring to a fat cap), **Donut** (a ring standing on the head, cut open where it meets it), **Chignon** (a
    wide flat disc), **Top knot** (a tall rounded cylinder). Radius, Depth and Lift size them; Both sides adds the
    mirror image (its Swirl the other way). **Use My Mesh** (select your mesh first) makes your own mesh the bun:
    it keeps its place, moves into its own section, and the mesh itself is never changed.
  - Each bun is a lock section (`Bun`, `Bun.001`, ... under the project's collection) holding the shape. Nothing grows
    until **Grow Hair** in the bun's panel (3 Draw: Braids, Buns, Cards > **Bun Shape**, shown while the shape is the active
    object): that is Convert Section on the bun's section, with its redo panel.
  - Model it like any mesh, in Edit Mode, and move, turn or scale the object: the hair reads the section live.
    Scaling the object doesn't thicken the hair.
  - The root: the open edge whose middle lies nearest the scalp (the Hair cap, else the Head). The tips: where the
    shape runs out (the top, or a donut's other cut end). The hair follows the mesh's edges ring after ring from the
    root, so a mesh of rings running round the bun traces cleanly. **Flip** takes the open edge farthest from the
    scalp instead (a donut or a tube; with one open edge it is greyed out and says why). **Mark Root** (Edit Mode:
    select edges first) makes those edges the root whatever the rule finds; **Clear Marks** (X) forgets them. While
    the shape is selected, orange arrows on it run from the root to the tips (Arrows root to tip in the panel).
  - A mesh modelled closed (a plain UV sphere) gets a hole round its point nearest the scalp: **Opening** is its
    radius. With **Wrap** (on) rings are first wrapped onto the shape, lined up from the opening to its far side, so
    a UV sphere lying on its side traces too: with its own edges (Wrap off) 0 of 18 guides reached its far side, with
    Wrap 32 of 32. Wrap needs a shape that every line from its middle leaves once (a ball, a funnel, a knot).
  - **Swirl** turns the hair round the bun from the root to the tips (an angle; 30° by default, 0 on a donut):
    straight hair meeting at one point on top reads as a pom-pom. The shape stays as modelled (under 0.01 mm).
  - All of it is one Geometry Nodes modifier on the shape, **AO Bun Shape** (Scalp, Flip, Opening, Wrap, Swirl): its
    settings are kept in the file, Blender's modifier panel shows them too, and the bun works in a file sent to someone
    without the add-on (its arrows and buttons apart).
  - From Python: `ob = hs.bun_shape("Bun", "FUNNEL", base, axis, radius=0.03, squash=0.75, lift=0.0085,
    scalp=cap)` (or `hs.bun_shape("Bun", my_mesh, scalp=cap)`), then `hs.hair("Hair Bun", "Bun", ...)` or Convert
    Section. `hs.mark_root(ob, edge_indices)` (`[]` clears), `hs.bun_braid.setting(hs.bun_braid.bun_modifier(ob),
    "Flip", True)`, `hs.bun_braid.root_info(ob)` (open edges, root edges, hops to the tip), `hs.bun_braid.arrows(ob)`.
  - Tested in background Blender (`tests/bun.py`): every preset traces from its root to its tip (24 guides each, 12
    on the donut), Flip runs a donut's hair from its other cut end, Mark Root and Clear Marks, a closed ball with the
    Opening, Swirl, the hair following an Edit Mode change of the shape, and a save and reload.
  - Cost of one change while editing (background Blender, 4-core laptop CPU): the AO Bun Shape modifier alone about
    15 ms; with Convert Section's hair at Viewport 0.1 about 210 ms (the children are what costs).
  - Not yet tried by hand in a window: dragging vertices in Edit Mode with the hair showing, the arrows, and the
    click placing for Add Bun. To check: Add Bun > Funnel, click a bun's middle in a side picture; Grow Hair; Tab
    into Edit Mode and drag the cap's vertices (G) with the hair showing; Flip on a Donut; Use My Mesh on a UV
    sphere (Shift+A) placed at the back of the head.
  - Not in this version: the gather point and the collar down onto the cap, Rope and Braid coverings on any shape,
    and Grow Hair as one button for every section.
- **Live hanging braids** (1.2.136): a braid that stays on your own curve. `hs.braid` and **Braid along Curve** stay
  as they were, with the same output.
  - By hand: draw a curve from the tie (or the scalp) down to where the elastic goes (Shift+A > Curve, or the Draw
    tool onto the head), keep it active, then 3 Draw: Braids, Buns, Cards > **Live Braid along Curve**. Its
    redo panel has Braid along Curve's settings (widths, guides, children, clump, frizz, weave, tail, tail locks).
  - The curve moves into a new section (`Braid`, `Braid.001`, ... under the project's collection) and stays visible:
    it shows the woven strands, and the hair grows from them (since 1.2.149 Grow Hair grows it: the button makes the
    shape alone, shown as tubes). Tab into Edit Mode and move its points: the braid, its
    tail and its hair follow. Moving, turning or scaling the whole curve works too.
  - The **Braid** panel (under 3 Draw: Braids, Buns, Cards, shown while the curve is the active object) holds its settings: Width
    Top, Width End, Weave Cycles (0: one per 5 widths), Strand Thickness, Depth, Tail, Tail Locks, Tail Stagger,
    Tail Flare, Seed, Scalp (the hair cap: the strands start on it and the tail locks run down inside the braid) and
    Head (the braid's flat face looks out from its middle). They are the inputs of one Geometry Nodes modifier on the
    curve, **AO Braid Weave**, kept in the file; Blender's modifier panel shows them too.
  - **Light while editing** (on by default, in the Braid and Bun Shape panels): while a live braid or a bun shape,
    or one of its points, is being dragged (G, R, S, or a tool's drag), its hair shows its guides only, and all of it
    again when the drag ends. Modifiers you hid yourself stay hidden.
  - The strands are braid()'s along the same path (within 0.02 mm, the same radii). The tail locks' random lengths
    and leans are drawn by Blender from Seed, so they differ from braid()'s, within the same ranges.
  - From Python: `hs.braid_live("Braid", curve_ob, width=(0.014, 0.010), tail=0.05, tail_locks=4, scalp=cap,
    head=head)`, then `hs.hair("Hair Braid", "Braid", ...)` or Convert Section. Change a setting with
    `hs.bun_braid.setting(hs.weave_modifier(curve_ob), "Tail", 0.08)`.
  - Tested in background Blender (`tests/braid.py`): the strands against braid()'s (with and without a cap), the
    button (its section, modifier and hair), the hair following a moved point in Object Mode and in Edit Mode (G),
    a save and reload (settings kept, still live), and Light while editing hiding and showing back just the
    modifiers it hid.
  - Cost of one change of the curve (background Blender, 4-core laptop CPU, the button's defaults: 28 guides a strand,
    90 children, Viewport 0.1): the AO Braid Weave modifier alone about 3 ms; the hair's guides only (Light while
    editing) about 23 ms; the whole hair about 1.5 s. A slow machine wants Light while editing on, or a lower
    Viewport share.
  - Not yet tried by hand in a window: dragging with the hair showing, and Light while editing itself (it watches
    for a drag ten times a second, so the first moment of a drag may still pay for the whole hair once). To check:
    draw a curve down the back of the head, Live Braid along Curve, Tab, select the last point, G and drag: the
    hair should drop to its guides while dragging and come back after; change Tail in the Braid panel; save, reopen,
    drag again.
  - Not in this version: Rope and Braid coverings on any shape, Make Editable, cornrows, French and Dutch braids.
- **Rope and Braid on any bun shape, and the gather point** (1.2.143): the hair of a bun shape (Add Bun) can lie on it
  three ways, its **Covering**: **Smooth** (the hair runs over the shape, as in 1.2.135), **Rope** (a rope of 2-6
  strands twisted together, wound round the shape) or **Braid** (a three-strand braid wound round it, plaits facing
  out). Braided Bun, `hs.bun` and Bun's click placing are unchanged.
  - By hand: select the bun shape; 3 Draw: Braids, Buns, Cards > **Bun Shape** > Covering: Smooth / Rope / Braid. Its settings sit
    under it: Strands (a rope), Width at the start and at the end, Turns (0: as many as fit), Plait length (a rope: Twist
    length), Start, **Set in** and Wind the other way. Add Bun's redo panel has Covering too.
  - **Set in** 1 (the default): the coil is set in by its own thickness, so its outside lies on the shape you modelled.
    0: it winds on the shape, as Braided Bun winds round its ball, and the bun stands that much bigger (a Ball of
    radius 3 cm with the default widths: about 8 cm across instead of 6).
  - The coil reads the shape as rings from its root (the edges the hair would follow), climbs by distance over it from
    the root opening to where it narrows near the tip (or to a donut's other cut end), and tucks its end in. A Ball or
    Chignon left as Add Bun made it is the exact ball `hs.bun` winds round: **Ball + Braid with Set In 0 gives
    `hs.bun`'s strands point for point** (and Ball + Rope a twisted bun's), pressed onto the cap and off the head the
    same way. Once you model the Ball, the coil is read off the mesh.
  - A Rope or Braid covering is drawn in Python, not live: it is **drawn again when you leave Edit Mode** (Tab) or let
    go of a drag (moving the bun, its gather point, a setting), each time as its own undo step. **Redraw while
    dragging** (in the panel) draws it at every change instead, without undo steps of its own (for a fast machine). The
    arrow button draws it again at once. An undo takes the bun as it is: an undone redraw is not drawn again by itself.
  - While a covering is on, the shape shows as a wireframe and the hair leaves it out (it grows from the strands
    alone, kept in the section's "covering" collection). **Grow Hair** in the panel then grows Braided Bun's hair (28
    guides a strand, 90 children, clump 0.5) on the strands; it follows each redraw.
  - **Gather point**: Add Gather Point in the panel (or Gather point in Add Bun's redo panel) puts a small ring on the
    scalp under the root opening, where the bun's hair goes in. Select it (the same button) and move it with G: a Smooth
    bun's hair runs down a short **Collar** from the opening onto the scalp there (live, a modifier); a Rope's or
    Braid's strands start there. The Hair Shapes tool's Root End **Tips At** takes the gather point too.
  - **Gathered hair**: Add Gathered Hair puts a second point 3 cm below the gather point: locks lie on the scalp from
    it up to the gather point (Gathered locks, Width). Move it with G; X removes it.
  - From Python: `hs.cover(shape, "BRAID", width_top=0.014, width_end=0.010, set_in=1.0)` (or `"ROPE", strands=4`,
    or `"SMOOTH"`), then `bpy.ops.hair_shapes.cover_hair(section=...)` or `hs.hair(name,
    hs.bun_braid.covering_collection(shape).name, ...)`. `hs.bun_braid.gather(shape, at=None)`,
    `hs.bun_braid.gathered_from(shape, at=None)`, `hs.bun_braid.ungather(shape)`, `hs.bun_braid.coil(shape, settings)`
    (the path), `hs.bun_shape(..., gather=True)`. The settings are kept on the shape (`shape.hs_cover`).
  - Tested in background Blender (`tests/cover.py`): Ball + Braid and Ball + Rope (Set In 0) against `hs.bun` (0.0000 mm
    apart, the same radii); both coverings on every preset and on a messy closed mesh of one's own (20 x 12 UV sphere,
    jittered, 40 % triangles), 12 to 9 mm wide: 95 % of the strands' surface within 0.6 mm outside the shape (most 1.9
    mm; a flat chignon 2.2-3.2 mm, its rim curving sharply), the coil ending 60-100 % of the way from the root to the
    tip in rings; the gather point (a Smooth bun's roots within 0.4 mm of the scalp and 4.2 mm of it, following it 19
    mm when it moved 2 cm; a braid's strands starting within 3.5 mm of it); Gathered hair; the redraw waiting for Edit
    Mode to end, not drawn again when nothing changed or after an undo; Grow Hair; a save and reload; a 1.2.135 bun
    shape's modifier brought up to date with its values. The other tests' verdicts are unchanged.
  - Cost of one change (background Blender, 4-core laptop CPU, Top knot, the default widths): while you drag, the shape
    alone, 6-30 ms (its covering's hair is not grown again then); after, the covering drawn again about 0.1 s, then its
    hair (Braided Bun's, Viewport 0.1) about 1.1-1.3 s.
  - Not yet tried by hand in a window: the timer's redraw after Tab and after a drag, its undo steps, the panel, and
    moving the gather point with G. To check: Add Bun > Funnel, Covering Braid in the redo panel; Tab, pull the cap's
    vertices out (G), Tab back: the braid should be drawn again on the new shape; Ctrl+Z twice; Add Gather Point and
    move it with G; Grow Hair.
  - Not in this version: cornrows, French and Dutch braids, Make Editable, and Grow Hair as one button.
- **Cornrows: a braid lying on the scalp along your curve** (1.2.144): a flat three-strand braid pressed onto the hair
  cap, taking hair in from the scalp beside it as it goes, as a cornrow does.
  - By hand: draw a curve over the head where the braid's middle runs, from the hairline back (Shift+A > Curve, or the
    Draw tool onto the head), keep it selected, Braids and Buns > **Cornrow (on your curve)**. The curve stays as the
    braid's shape in its own section; move its points (Edit Mode) and the braid is drawn again when you leave Edit Mode
    (or let go of a drag), as a bun's covering is. Its settings: Hair tab > **Scalp Braid** (Start width, Full width,
    Pick-up width, **Parting**, Plait length, Seed), and Grow Hair there.
  - What is drawn: the three strands along the curve laid onto the cap, half sunk (lifted 0.55 of their width), widening
    from Start to Full width; and a pick-up sheet each side: at each crossing on that side, the hair from the scalp
    between the braid's edge and the parting line, lying flat and slanting forward into the braid there. The parting
    line is Pick-up width from the braid's middle, or half-way to the next scalp braid, less half of **Parting** (1.5
    mm by default: a thin line of scalp shows between rows; 0: the rows touch). Two rows never root the same scalp, and
    a row's neighbours are drawn again when it moves. Every root is on the cap: pick-ups that would root past its rim
    (the face, the neck) are left out. Where the curve leaves the cap the pick-ups stop and the braid goes on along the
    curve as it is.
  - From Python: `hs.scalp_braid(name, curve_or_points, cap=..., preset="CORNROW", pickup=0.012, parting=0.0015, ...)`
    (returns the curve; the rows beside it are drawn again), `hs.scalp_braids.draw(curve)`,
    `hs.scalp_braids.braid_rows(cap, starts, ends)` (straight rows over the scalp), `hs.scalp_braids.path_of(curve)`,
    then `bpy.ops.hair_shapes.cover_hair(section=...)`. The settings are kept on the curve (`curve.hs_scalp`).
  - Tested in background Blender (`tests/scalp_braid.py`, a 9 cm sphere head and a cap open at the face and nape):
    every root (strands and pick-ups) within 1.6 mm of the cap (they sink 1-1.5 mm into it), none on its rim, none
    past where the curve leaves it; the braid lifted 0.55 of its width; two rows 2 cm apart: no root nearer the other
    row, the nearest roots of the two 1.5 mm apart (Parting 1.5 mm), 0 mm at Parting 0; Grow Hair (398 guides, roots
    within 0.5 mm of the cap); the redraw after Edit Mode, and the neighbour's parting following on the next tick; the
    button; a save and reload. The other tests' verdicts are unchanged.
  - How it looks was **not judged by eye**: nothing was rendered against a cornrow reference. To judge it, render
    (Cycles, a close three-quarter view and one from above) six rows from the hairline to the nape on a real head and
    cap, with Grow Hair on each, beside a photo of cornrows: are the plaits standing out, do the pick-ups read as hair
    swept into the braid rather than as sheets, is the parting line visible but thin, and does the braid's start at
    the hairline look rooted.
  - Cost of one change (background Blender, 4-core laptop CPU, a 28 cm row): while you move points in Edit Mode, the
    curve alone, under 1 ms (the braid and its hair wait); on leaving Edit Mode the braid drawn again in 40-75 ms, then
    its hair (Braided Bun's settings, Viewport 0.1, 398 guides) about 1.6 s, 1.7 s in all.
  - Not yet tried by hand in a window: drawing the curve onto the head, the button, the panel, the redraw after Tab and
    its undo steps. To check: set the Head and make the Hair cap; draw a curve from the forehead over the top to the
    nape; Cornrow (on your curve); Grow Hair; draw a second curve 2 cm beside it and make it a cornrow: the first
    row's pick-ups should stop half-way; Tab into the second curve, move its points, Tab out; Ctrl+Z.
  - Not in this version: French and Dutch braids (raised), a loose tail where the curve leaves the scalp, a braid
    round a point (a crown), Make Editable.
- **French and Dutch braids, the tail, and a braid round a point** (1.2.145): the scalp braid (1.2.144) raised and
  crossed either way, a loose tail where it leaves the scalp, and one wound round a point.
  - By hand: Braids and Buns > **Scalp Braid (on your curve)** > Cornrow, French or Dutch. The Scalp Braid panel has
    **Preset** at its top (it sets Raised, Cross under, the widths and Pick-up width; change any after), **Raised** (0:
    a cornrow, half sunk; 1: standing on the scalp, lifted 0.9 of its width, its pick-ups reaching 1.5 x as far and
    rising to it), **Cross under** (on: the side strands cross under the middle, the plaits standing out, a Dutch
    braid; off: over it, a French braid), and **Tail** and **Tail locks**.
  - **The tail**: where the curve leaves the cap (the nape) the braid goes on along the curve with no pick-ups, is
    gathered at the curve's end and falls on as loose hair, Tail long (4 cm by default; 0: none). A cornrow that runs
    past the cap gets one too.
  - **Scalp Braid around a Point**: put the 3D cursor on the scalp (Shift+right-click), click it: a braid (French by
    default) wound round the cursor in a spiral out to Radius in Turns, its turns two pick-up widths apart, starting no
    nearer the middle than one. The braid's own turns share their partings as two rows do: each takes hair in up to
    half-way to the next. Its curve is a scalp braid like any: move its points, change it in the panel.
  - From Python: `hs.scalp_braid(name, curve_or_points, cap, preset="FRENCH" or "DUTCH", raised=..., under=...,
    tail=0.04, tail_locks=3)`; `hs.scalp_braids.around(name, cap, centre, radius=0.06, turns=1.0, preset="FRENCH",
    start=0.0, clockwise=False)` (returns its curve).
  - Tested in background Blender (`tests/scalp_braid.py`): one row as Cornrow, French and Dutch: lifted 0.55, 0.90
    and 0.90 of its width, the raised ones' pick-ups reaching 44 mm (Pick-up width 3 cm x 1.5), every root within 1.5
    mm of the cap; French and Dutch the same weave mirrored through the scalp (their strands 6.4 mm apart through it
    on average, 0.7 mm along it), and a Dutch braid with Cross under off is the French one to 0.01 mm; the tail (3
    strands and 3 locks, ending 34 mm below the curve's end; no pick-up within 12 mm of the hanging part); a Dutch
    braid round the crown in 2 turns: every root on the cap, none on the wrong side of its own turn (without the
    turns sharing partings, 186 of 346 were); the Around a Point button. The other tests' verdicts are unchanged.
  - How they look was **not judged by eye**: nothing was rendered against a reference. To judge them, render (Cycles,
    a three-quarter view and one from behind, Grow Hair on each) a French and a Dutch braid from the hairline down the
    middle of the head to the nape with its tail, beside photos of each: does the French one lie in the hair and the
    Dutch one stand out, do the pick-ups read as hair swept up into it, is the tail gathered at the elastic; and a
    crown braid round the crown (Around a Point, 2 turns) from above: are its turns edge to edge with a thin parting.
  - Cost of one change (background Blender, 4-core laptop CPU): while you move points in Edit Mode, the curve alone,
    under 1 ms; on leaving Edit Mode a French or Dutch row drawn again in about 40 ms, a crown braid of 2 turns in
    110-170 ms, then its hair grown again (Braided Bun's settings, Viewport 0.1): about 3.1 s in all for a 28 cm French
    braid with its tail, about 2.1 s for a cornrow with one.
  - Not yet tried by hand in a window: the preset menu, the panel's new rows, the tail on a real head and cap, Around
    a Point with the 3D cursor. To check: draw a curve from the forehead over the top to below the nape; Scalp Braid >
    French; Grow Hair; tick Cross under; set Tail to 8 cm; then Shift+right-click the crown, Scalp Braid around a Point,
    Turns 2 in the redo panel.
  - Not in this version: Make Editable for old buns and braids, and Grow Hair as one button.
- **Shape first, and old buns and braids made editable** (1.2.149).
  - **Live Braid along Curve** makes the shape alone now: the curve with its weave, shown as tubes. **Grow Hair** (4
    Grow Hair, or the Braid panel's Grow Hair) grows its hair with the braid buttons' settings (28 guides a strand, 90
    children, clump 0.5, spread 1.2 mm), as the button grew it before. A covered bun's or a scalp braid's Grow Hair
    draws the covering (the braid) again first when its shape changed since it was drawn. Add Bun already made the
    shape alone.
  - **Braid along Curve** and **Braided Bun** still grow their hair at once, as before. With a project, their hair
    now goes into the project's Hair collection (their sections were already under the project), so Gather into
    Project finds nothing outside it. Their Python calls (`hs.braid`, `hs.bun`) are unchanged. Cards to Hair is not
    changed here.
  - **Make Editable** (3 Draw: Braids, Buns, Cards, under Braid and Braided Bun; one undo step): select an old braid
    or bun (made with Braid along Curve or Braided Bun, or `hs.braid` / `hs.bun`: fixed strands), a strand or its
    hair, and click it.
    - A braid becomes a **Live Braid** on a curve along the path its strands were woven along, with its widths, weave
      cycles, tail and tail locks read back from the strands. Move its points; its settings are in the Braid panel.
    - A bun becomes a **Ball** bun shape with a Braid covering (a Rope of as many strands, twisted) at Set in 0, the
      ball, start, turns, widths and plait length read back from the strands, so the covering winds round the same
      ball. Its settings are in the Bun Shape panel. Its gathered locks stay as they were.
    - The hair stays and grows from the new strands. The old strands and tail locks are removed.
    - A bun wound with an Underside other than 160 degrees (or its strands moved by hand) is no Ball's: it is left as
      it is, with a message saying how far off the nearest Ball it is.
    - How: the strands' offsets from their path add up to nothing in the plane square to it, so the mean of where
      that plane cuts them is the path; the ends come from the strands easing in at the tie and out at the elastic.
      A bun: bun() itself (its ball, the coils pressed onto the scalp and off the head) fitted to that path; the
      button's round numbers (radius and lift to 0.1 mm, depth to 0.01, start to a degree, Turns as many as fit) are
      kept when they fit as well.
  - From Python: `hs.make_editable(section)` (a collection or its name) returns (the curve or the bun shape, what was
    read: kind, path, width, and weave and tail, or the ball's settings); `hs.old_sections.rebuild_path(strands)`
    rebuilds a path alone.
  - Tested in background Blender (`tests/editable.py`, a 9 cm sphere head and its cap): Make Editable on a Braid along
    Curve braid without a tail and on one with a 5 cm tail and 4 tail locks: the curve lies within 0.053 and 0.072 mm
    of the path the strands were woven along, and that path within 0.050 and 0.109 mm of the curve (the 0.109 at the
    tail braid's elastic); widths 14 and 10 mm, weave cycles 2.644 and 2.478 (made with 2.644 and 2.479), tail 50.1 mm
    (made with 50), 4 tail locks. Braided Bun with its defaults, braided and twisted (two runs; the fit varies a
    little between runs): away from the scalp the old coil lies within 0.097-0.098 mm (braided) and 0.022-0.054 mm
    (twisted) of the new one; counting the coils bun() pressed onto the cap, 0.22-0.23 mm and 0.026-0.144 mm (bun() pressed each point along the normal of the cap's nearest face, so a few
    micrometres' difference in the base can move a pressed point by a few tenths of a millimetre). The hair follows
    the covering; Grow Hair after moving the shape drew the covering again first; Underside 140 refused, nothing
    changed; Live Braid along Curve grows no hair, Grow Hair grows it; with a project the two buttons' hair is in its
    Hair collection and Gather finds nothing outside. Probed besides (not in the tests): a clockwise bun started at 30
    degrees and a bun of Turns 2 came back 0.3-0.45 mm off at their worst point, a 2-strand twisted bun was refused.
  - `tests/braid.py`: Live Braid along Curve no longer grows hair, so the test grows it with the section's Grow Hair
    (the same settings) before checking it; its verdicts are otherwise unchanged.
  - Cost (background Blender, 4-core laptop CPU): Make Editable on a braid about 1.4-1.8 s, on a bun 8.4-10.4 s (the fit
    of bun() to the path). Nothing is redrawn while editing afterwards beyond what a Live Braid or a covering costs
    already.
  - Not yet tried by hand in a window: the Make Editable button on a real file. To check: open a file with a braid
    made by Braid along Curve and a bun made by Braided Bun (1.2.125 or later); select the braid's hair, Make Editable,
    Tab into the curve and move a point; then the bun's hair, Make Editable, and in the Bun Shape panel change Turns
    and Start; Ctrl+Z once each to see the old ones back.
  - **The same every run, and nearer where pressed** (1.2.157). Make Editable gives the same result on the same file
    every time (it always did); `tests/editable.py` did not: Blender's `bmesh.ops.create_uvsphere` numbers the faces of
    the test's head and cap differently from run to run, and a point over the edge between two faces is equally near
    both, so which face's normal bun() pressed a coil along changed with the numbering, and so did the old bun the test
    made. The test now builds its spheres in a fixed order: five runs in a row gave the same numbers. Make Editable now
    also tries the bun standing straight out of the scalp (the Bun button's axis: the scalp's normal at the base), and
    for the round numbers the lift from the ball's centre and the start to the whole degree on either side, each kept
    only when the strands fit it as well. Braided Bun's defaults now come back as made (radius 30 mm, depth 0.75, lift
    8.5 mm, start 0, Turns as many as fit): braided, the old coil within 0.077 mm of the new one, pressed coils
    included (0.48 mm before); twisted, 0.025 mm away from the scalp and 0.34 mm counting the pressed coils (0.45 mm
    before). The 0.34 mm is the edge between faces again: with the very settings it was made with, a ball moved a
    ten-thousandth of a millimetre moves a pressed coil up to 0.36 mm, so it cannot come nearer without changing what
    `hs.bun` and `hs.cover` make (they are unchanged). Cost: Make Editable on a bun 12.3-15.3 s (8.4-11 s before; the
    extra fit), on a braid unchanged. Not tried by hand in a window; to check, as above, then Make Editable on the
    same old bun twice (Ctrl+Z between) and compare the Bun Shape panel's numbers.
- `hs.scalp_ring(cap, centre, radius, lift, start, sweep)` and `hs.scalp_spiral(cap, centre, r0, r1,
  turns, lift)`: paths over the scalp round a centre, with distances measured along the scalp. Use
  them for a braid that wraps a crown, a bun's base or a halo.
  - Pass the hair cap, not the head, so a path can't climb a horn or an ear.
  - Give `lift` as about 0.85 × the braid's `width`, so the plaits lie on the scalp.
  - Space rings about 1.4 × `width` apart, or set a spiral's (r1 − r0) / turns to that. The braid is
    1.8 × `width` across, and neighbouring rings press together.
- `hs.tie(name, center, axis, radius)` makes a smooth elastic with its opening along the hair.
  From 1.2.91, ties share a dark ribbed fabric by default. Pass `material=hs.tie_material(
  "Band", colour=(0.08, 0.02, 0.04), ribs=0)` for a smooth band in a different colour.
  In Blender 5.3 a material's display colour alone can leave the shader white in a render.
  The helper sets both colours. Passing your own material uses it unchanged.
  Pass `parent=head` (1.2.93): the tie follows the head and sits beside its hair in the Outliner.
  Without it the tie joins the active collection. On hair15 that was the reference mesh's collection.
  From 1.2.93 a tie is built as mesh data, so the selection and the active object stay as they are.
  Before, it ran Blender's Add Torus. With a mesh in Edit Mode that added the torus to the mesh being
  edited, then renamed and turned that object.
- `hs.strip(name, root_points, tip_points, rows)`: a mesh sheet with its root edge creased.
  - It suits flat sections that lie on the head, where a round tube would stand too far off it; you
    can also sculpt it further.
  - Guides follow its columns, so give it as many columns as you want guides.
  - Keep its loops running across the hair, and its root edge creased (`crease_edge` = 1).
- **Geometric shapes:** any low-poly mesh shell over the head converts too, the easiest kind to
  model by hand: a few boxy faces per section, rooted by a creased edge or a UV seam along the
  hairline or part. `hair(smoothness=, density=)` rounds it (Catmull-Clark levels) and makes it denser
  (each level doubles the guides across it) before the guides are taken, and `layers=True` breaks it
  into wandering clumps of wandering strands. Low poly with smoothness 2 and density 2 gave about 200
  guides on a long-hair shell.

### Locks drawn as curves and walls (Hair Shapes)
The easiest polygonal hair shapes: curves over the head, walls between them. **Hair Shapes** is HairMesh
by Riel (a port of Stylized HairMesh Creator by catarackta, GPL-3.0-or-later), inside this add-on.
Its own curves, walls, crowns, guides, symmetry and conversion are used as they are; Hair from Shapes
only adds the root of each converted lock and the strands.
- **By hand:** sidebar > Hair > **+** beside Project (New Project, with the head active or set as Head; it
  starts with Group 1, selected, and the curves drawn next go into it: see Groups by hand and Curves always in a
  group below),
  then the Hair Shapes tool (Shift+Alt+H): **2** draws a curve (click along the head root first, Enter), **F** makes
  walls between the selected curves (Alt+F closes them into a volume lock). In the Select sub-tool (1),
  Alt+A then A twice selects every curve in the order drawn, the order F needs. The new walls stay
  selected: Width Segments and Bulge (D, Selection) set them all at once. **D** > Build Meshes >
  **Build Meshes**, Confirm (called Conversion > Convert before 1.2.131; the operator is still
  `hairmesh.convert`). Then **Grow Hair** (Hair tab, 4 Grow Hair, since 1.2.147; Strands from
  Hair Shapes before): one live hair object per group. Grow Hair builds the meshes itself when the group's
  curves or walls changed, so Build Meshes by hand is only for looking at the meshes first. Pick **All
  sections** (the sections without hair get it) or one section (its hair is made again with the settings, so
  a fringe and a hanging lock each get their own). Its settings (the Adjust Last Operation panel)
  include Clump size, Clumping, Clump shape and Tip spread, Frizz, Noise and Add strays; without them
  the hair reads as clean CG plastic. Trim, Thin tips, Thin bias, Clump lengths and Tip fade set how the
  ends look (see Ends below); without them every lock ends on one line.
  - **The banner over the view** (1.2.167): after Build Meshes the tool writes one line at the top of the 3D view.
    A pending preview always reads CONVERSION PREVIEW (orange) with Confirm or Cancel, hidden groups or not. A
    confirmed Baked or Live view counts only what is on screen: with a group's eye closed (or its collection hidden)
    Baked reads "1 of 2 converted meshes shown", and with every converted group hidden there is no line at all,
    since nothing of them shows. Hair Studio's reference view never draws it (its main view and other workspaces
    do), and the line moves right of Blender's view name at the top left, or under it when there is no room.
    Tested in `tests/banner.py` (a project made in memory and the studio's screen, no drawing). **Not tried by hand.**
  - **Look** fills all of them at once with what a hime wig took on a life-size head: **Combed** for
    hair combed smooth to where it's gathered (a back, sides into a bun, the layers under the hair),
    **Fringe** for a blunt-cut fringe, **Hanging Lock** for a lock that hangs free, **Curled Lock** for
    one whose end curls (Hanging Lock's cut ends thin a curl in the lock's last third to a few wisps;
    here they stay full to the tip, with 60 points along each strand for the turn), **Pointed Fringe** for
    a fringe that stays whole and breaks into a few big points at the hem (swept or anime bangs: 30 mm
    clumps pulled 0.95 of the way in over the last 30%). Pick the group, then
    its Look; change single settings after that if needed. Every Look gives each guide 12 x 24
    copies: with 6 x 14 the scalp showed between the streaks of sides combed into a bun (Cycles).
    Combed spreads each copy's strands 5 mm (Wander 2) and gathers its clumps only near the ends (shape
    0.8): with 1.2 mm and clumps from the root (0.5, before 1.2.29) sides combed into a bun, seen at a
    grazing angle (the 45 and side views), split into cords with skin between them.
  - **Flyaways** (1.2.89) lets a share of the existing second-layer strands stray a little farther.
    To keep one hair object per section, turn **Add strays** off. Start with 2% Flyaways and
    8 mm **Flyaway wander**. That extra wander grows from zero over a quarter of Wave length.
    The roots stay put and the strand count stays the same. In code pass
    `layers=dict(flyaways=0.02, flyaway_wander=0.008)` to `S.strands`, or set them on
    `hs.strand_layers`. Use ordinary Wander 2 to fill gaps first. On a combed part, increasing it
    from 2.8 to 5 mm and using 9 × 12 copies closed thin lines of scalp in the back view.
  - **Root taper** (1.2.90) softens a sharp hairline by easing the strand radius up from the root.
    Try `root_taper=0.005` on an exposed edge with at least two points in the first 5 mm. Longer
    distances show more skin. Leave the part at zero if it already shows enough scalp. On existing
    strands, `hs.taper_roots(ob, length=0.005, root=0.1, variation=0.5)` starts at 10% radius
    and reaches full width after 2.5–5 mm. Setting length to zero restores the old profile.
    **Root fade** controls how far the strands wander. Both controls keep roots attached.
  - **A feathered start for an exposed hairline** (1.2.172). A nape or a hairline whose roots all
    lie on one row (the cap's rim, a traced root row) starts on one line, however soft each strand
    is: every strand fades in over the same few millimetres from the same place, and the edge reads
    as cut out with a ruler.
    - **Root stagger** gives each strand its own start. It stays at Root radius for a random 0 to
      Stagger along it, then eases to full width over Root taper as before. So the strands come in
      at different heights and the edge feathers, as a real nape does.
      - Nothing else changes. No root moves, and no strand is added, removed, cut or lengthened.
        The tips, Tip fade and Thin tips stay as they were, and so do the shapes.
      - On short hair the stagger is at most **Stagger Limit** (a quarter) of each strand's own
        length, so a short strand stays mostly full. Set Stagger Limit on the modifier.
      - Root taper 0 still leaves the profile as it is, whatever the stagger.
    - **Grow Hair** now has the taper's own settings under Root taper in its redo panel. They show
      while Root taper is over 0:
      - **Root radius**: the width at the root, as a share of the full width; 0.1 by default.
      - **Taper variation**: each strand's taper is shortened by a random share up to this, 0.5 by
        default.
      - **Root stagger**: 0 (off) by default.
      With Root stagger 0 these are what Grow Hair always gave, so the defaults grow the same hair.
    - 5 Style: Hair Settings shows Root Stagger (mm) on the Root Taper modifier, beside Root Taper,
      Root Radius, Variation and Seed.
    - From code:
      ```python
      hs.hair(..., root_taper=0.004, root_radius=0.1, root_variation=0.5, root_stagger=0.012)
      S.strands(groups, ..., root_taper=0.004, root_stagger=0.012)       # passed on to hair()
      bpy.ops.hair_shapes.grow_hair(section="Nape", root_taper=0.004, root_radius=0.05,
                                    root_variation=0.3, root_stagger=0.012)
      hs.taper_roots(ob, length=None, root=None, variation=None, seed=None, stagger=0.012)
      ```
      `taper_roots(ob, ...)` changes a grown hair in place. A setting passed as None keeps the
      modifier's value, so the last line adds a stagger and keeps the rest. It also takes
      `stagger_limit`.
    - **Count the points in the taper first.** A strand has Points points along its whole length.
      24 points on a 25 cm lock lie about 11 mm apart, so a 5 mm taper has no point inside it. It
      fades in one step, straight from the thin root to full width at the next point. That reads as
      a hard edge whatever Root radius, Taper variation and Root stagger say.
      - `hs.root_taper_points(ob)` reads the strands as the viewport evaluates them and changes
        nothing. It returns the median spacing at the root (`step`), the median number of points
        strictly inside the taper (`inside`), and how many strands have none there
        (`one_point`, `share`).
      - When half the strands or more have no point there, `hint` names the Points, or the Root
        taper, that would give it about three. Example: "Coarse: Root taper 5 mm has no point inside
        it on 100% of the strands (points 14.3 mm apart), so it fades in one step. Points 62 (now 8),
        or Root taper 42.9 mm or more, would give it about 3 points".
      - Grow Hair reports that line as a warning when it grows hair with a Root taper. It never
        changes a setting for you.
      - The stagger itself is no smoother than the points either. Its starts fall between points,
        so give the stagger a few points too.
    - **Older hair.** The node group is now version 2 (`hs_version`), with Stagger and Stagger Limit.
      It follows the 1.2.166 rule (see "Older grooms keep their node groups" in the Gotchas).
      - Hair that has the older "HS Root Taper" keeps it, its name, nodes and settings. That holds
        when new hair is grown beside it, and when `taper_roots` is called on it without a stagger.
      - New hair gets the new group, "HS Root Taper.001" in such a file, and later hair reuses it.
      - `taper_roots(ob, ..., stagger=...)` over 0 moves only that hair's modifier to the new group.
        Its Length, Root, Variation and Seed are kept. The older group is never changed or renamed.
    - **Tested** in background Blender on made-up straight locks with no children, frizz or noise,
      reading every strand's evaluated radii (`tests/root_taper.py`):
      - Stagger 0 against a copy of the 1.2.171 group, at Variation 0 and 0.6 and two seeds: the
        same radii to the bit. Length 0 with a 10 mm stagger changes no radius.
      - 64 strands of 10 cm with points 0.5 mm apart, Root taper 4 mm, Root radius 0.1, Variation
        0, Root stagger 12 mm. The last point at Root width lies 0.0 to 12.0 mm from the root,
        the first at full width 4.5 to 16.5 mm. Full width at 4.5 mm: 3 % of the strands; at
        8 mm: 25 %; at 19.2 mm: all. Every point, strand length, point count and tip radius is
        that of the hair without a taper. No strand thins again on its way up.
      - Strands of 9.7 to 16.3 mm with a 20 mm stagger: Root width reaches at most 25 % of a
        strand's length, and on average 71 % of each strand's points are at full width.
      - Older groups, the Hair Settings slider, the hint (8 points on a 10 cm lock: every strand
        one step; 101 points: 4 points in a 5 mm taper, no hint), and Grow Hair's settings, warning
        and redo panel.
      - `tests/grow.py`, `tests/group_reuse.py`, `tests/panels.py` and the Root Taper part of
        `tests/density.py` pass unchanged.
    - **Not done:** nothing was rendered, and it was not tried by hand in a window or on a real
      head. To judge it, grow a nape with Root taper 4 to 6 mm and Root stagger 8 to 15 mm, Points
      enough for about three in the taper (Grow Hair's warning says), and render the back at render
      density beside the reference. A viewport picture at the working share shows a tenth of the
      strands and reads sparser.
      - The stagger does not lower the hairline. Hair still roots only on the cap. A nape that
        grows lower than the cap needs a larger cap.
      - The starts are spread evenly over the stagger: about as many strands begin late as early.
  - **Clump shape** says where along the strands the clumps gather. Up to 0.5 the pull starts at the
    root (grooves down the hair; 0.5 grows evenly). Over 0.5 the hair stays whole and only its last part
    gathers: 0.8 the last 40%, 0.85 the last 30%. Before 1.2.28 the values over 0.5 still pulled a fifth
    of the way at mid-length, so a fringe gathered into points at the hem showed long slits from near
    the part down. **Clump size** sets how many points: the hem of a 10 cm wide fringe got ~14 small
    points at 14 mm, 4-5 big ones at 30 mm. Strong clumping (0.95-1) needs short cuts (Clump lengths
    0.03): long ones cut off the converged ends and leave blunt brushes.
  - **Even roots** (on by default) adds guides between two neighbouring guides that lie much farther
    apart than the average two, blending their shapes, so the new ones converge where the pair does.
    Density gives every wall the same number of guides, so a wall between strokes drawn far apart (a
    front hairline 6 cm wide beside walls of 2 cm) got its guides 7 mm apart and showed as stripes with
    the scalp between them. With it the stroke spacing no longer sets how thick the hair is.
  - **Volume** (Combed and Pointed Fringe 1, Fringe 0.5, Hanging and Curled Lock 0) spreads the strands through the hair's thickness:
    each streak of strands goes toward the head by its own share of the gap, most of them near the shape,
    some down to the scalp. A section drawn on the outside of the hair (on a reference) needs it: without
    it the hair is a hollow shell, the scalp shows in lines between the streaks, and from the side the
    sheet floats off the head. Only hair within 4 cm of the head fills down to it, so a lock hanging
    free is left alone.
    A swept fringe drawn on the reference with Pointed Fringe at Volume 0 (before 1.2.34) looked right
    from the front, but from the side a dark hollow showed between it and the brow and its points hung
    as a separate curtain. Check a fringe from the side as well as from the front.
- **A drawn curve's root is always on the head** (1.2.132), whatever the view: Anchors, Lock and
  Freehand with Project On Surface or Head.
  - A first click or a stroke's start off the head lands on the head's point nearest the cursor's ray:
    the outline beside the cursor. It is lifted as a click on the head is (Anchors and Lock: 1.2 %;
    Freehand: Distance from Head and Root Rise as before). Before, it went on the plane facing the view
    through the orbit pivot. In the test a click 2 cm beside the head's outline put the root 20 mm off
    the head with the pivot at the head's middle, and 215 mm with the pivot 30 cm in front of it.
  - A Freehand stroke drawn from its tip, started in the air and ending on the head, is turned round:
    its root is the end on the head. It counts as drawn from the tip when the cursor went more than
    24 px (at UI scale 1) in the air before it reached the head. A stroke pressed closer to the outline
    still starts where it meets the surface (1.2.36). A stroke that starts and ends in the air gets its
    root on the outline nearest the press.
  - With a **Hair cap** set (the scene's, shown or hidden) roots go on the cap. A root aimed at the
    head outside it (the face, the neck) or past it goes to the cap's point nearest where it was aimed:
    its edge. A cap made for another head is not used: one parented or bound (Surface Deform, Shrinkwrap) to
    another mesh, or tied to none and tagged (`hs_cap_of`) with another name (1.2.160).
  - A root moved later slides over the head (or the cap) and stays on it: dragged in Select, moved
    with G, or with the gizmo's move. It keeps the height it had over the surface, up to 1.2 % or the
    Distance from Head if that is more. A dragged root goes where the cursor aims. A root is the first
    anchor of an open hair curve that is attached to nothing and is in no other curve except as its
    first anchor. R and S, Shift's slide along a curve, and the scripted (non-modal) G and gizmo move
    it as before.
  - Unchanged: an end that falls on a lit anchor welds into it, one on a curve's body attaches to it,
    and Ctrl joins neither. Each decides from what is under the cursor, and a turned stroke's ends keep
    what they were pressed and released on. A lock between selected anchors starts at their centre.
    Project On Reference keeps its own way to the head (Root Rise from the head under the reference).
  - With the head hidden (its eye off) roots land as before: on the meshes, or on the plane facing
    the view through the pivot.
  - Scripted: `draw_curve(points_json=...)` puts the first point on the head's closest point, at its
    height over it up to 1.2 %. `stroke_json` does the same and turns a stroke whose first point has no
    normal and whose last has one.
  - Tested in background Blender on a made-up ball head with a cap (`tests/draw.py`): the core with
    rays from cameras, a Freehand stroke's samples taken as the Draw takes them, the operator's scripted
    forms, and the move of a root. **Not tried by hand in a window.** To check it by hand: with Anchors,
    orbit so the pivot is far in front and click first in the air beside the head (the first anchor
    should sit on the outline beside the cursor). With Freehand, drag from below the chin up onto the
    cheek and release there (the curve's first anchor should be at the cheek). Press just above the top
    outline from behind and drag down (it should start at the edge, as before). Set a Hair cap and click
    first on the forehead (the root should be at the hairline above). Drag a root anchor off the head,
    then move it with G and with the gizmo's arrows (it should stay on the head). Start a stroke on a
    lit anchor, with and without Ctrl (it should weld, then not).
- **Off the head a curve no longer depends on the view** (1.2.134): Anchors, Lock and Freehand.
  - The rule: a point off the head lies as far from the head's upright middle line as the point before
    it, so the hair hangs straight down round the head (on the upright cylinder about that line through
    the point before, closed by a dome above it). Where the cursor passes outside that, the point is the
    one under the cursor nearest to it. Before, it went on the plane facing the view through the last
    point, so the same lock drawn from the front and from the side made two curves.
  - Measured in `tests/draw.py` (made-up ball head): the same lock, as seen from the front, from 45°
    and from the side, drawn in each view. A lock that wraps round the head as it hangs: the three
    curves were up to 35 mm apart before, 9 mm after (Freehand); 36 mm and 8 mm with Anchors clicks.
    A lock hanging straight down: 7 mm both before and after (the head behind it, which a stroke drawn
    in front of the head lands on from the 45° view). A lock that sweeps out from the head or forward
    is not on the rule's surface: it keeps its distance from the middle line, and its three curves
    were 41 to 54 mm apart before and 69 to 96 mm after. Draw such a lock with Alt. (Changed in 1.2.142:
    see the next point.)
  - Hold **Alt** while drawing for the old way: the part off the head hangs on the plane facing the
    view through the last point on the head, and lands on nothing. The side-lock and curl recipes
    below use it and are unchanged.
  - With the head hidden a first point in the air still goes on the plane facing the view through the
    pivot; the points after it hang by the rule.
  - Unchanged: points on the head, welding, attaching, Ctrl, the Freehand fit, Distance from Head and
    Root Rise.
  - Tested in background Blender only. **Not tried by hand in a window.** To check it by hand: draw a
    lock from the side that leaves the cheek and hangs past the jaw, then orbit to the front (it should
    hang straight down beside the face, not swing in or out). Draw the same lock from the front and
    compare. Draw one with Alt held from the cheek (it should follow the view, as before).
- **Off the head: round the head, or as drawn** (1.2.142): Anchors, Lock and Freehand.
  - How to predict a point: the points off the head go together, from where the lock left the head.
    While you draw down and stay inside the head's outline at the height the lock left it, the lock hangs
    round the head (every point as far from the head's upright middle line as where it left, as in
    1.2.134). Once the stroke goes up past where it left, or out past that outline, the whole part off
    the head lies on the plane facing you through where it left, as with Alt: a fin, a spike or a lock
    that sweeps out is drawn as you see it. Freehand moves the points already drawn when the stroke
    crosses; Anchors moves the run's earlier anchors at the click that crosses. A wrap and a sweep out
    look the same on screen until the stroke passes the outline, and a wrap never passes it.
  - Why: 1.2.134 put every point off the head round the head, on a cylinder closed by a dome. A mohawk
    fin drawn upright from the side curled round the head (in a by-hand try it needed Alt on every
    point), and a lock sweeping out or forward came out further apart from view to view than on the
    plane facing the view.
  - Measured in `tests/draw.py` (made-up ball head 9 cm across, cameras 60 cm away at the front, 45°
    and the side; the same lock drawn in each view): how far apart the three curves are at most, in mm,
    Freehand / Anchors. "Plane" is before 1.2.133 (and Alt); 1.2.134's column was measured with its rule
    put back in the same test.

    | Lock | Plane | 1.2.134 | 1.2.142 |
    |---|---|---|---|
    | hangs straight down | 7.4 / 1.8 | 7.4 / 3.6 | 7.4 / 3.6 |
    | wraps round the head | 34.9 / 35.9 | 9.1 / 8.1 | 9.1 / 8.1 |
    | sweeps out | 40.9 / 39.1 | 96.1 / 96.1 | 40.9 / 39.1 |
    | sweeps forward (45° round) | 53.9 / 53.2 | 69.3 / 67.1 | 59.9 / 57.5 |
    | fin standing up (2 cm right of the middle) | 26.3 / 0.8 | 27.0 / 29.9 | 26.3 / 0.8 |
    | fin sweeping back | 77.0 / 52.3 | 75.1 / 29.4 | 77.0 / 52.3 |
    | spike out from the side | 77.6 / 75.4 | 89.4 / 90.5 | 77.6 / 75.4 |
    | fringe sweeping forward over the face | 50.3 / 56.4 | 48.7 / 55.1 | 50.3 / 56.4 |

    The fin standing up drawn from the side is 0.9 mm (Freehand) and 2.2 mm (Anchors) off the fin;
    1.2.134 had it 5 and 15 mm off. Most of what is left in the table is what one view can't show: a
    lock coming straight at the camera, or a lock hidden behind the head from that side.
  - Not better everywhere: the lock that sweeps forward stays inside the outline from the front and from
    45°, so it hangs round the head there: up to 6 mm further apart than on the plane. Draw it from the
    side, or with Alt. A fin that sweeps back over the crown came out closer from view to view in
    1.2.134 with Anchors (its dome bent the fin back on its own); now it is as on the plane, exact from
    the side.
  - Hold **Alt** (Freehand) for the plane facing you through the last point on the head at any time;
    the points drawn with it land on nothing. Anchors has no Alt.
  - Unchanged: roots on the head or the scalp, welding, attaching, Ctrl, locks between anchors,
    Distance from Head and Root Rise, the Freehand fit. From Python, `rooted.hangPoint` (1.2.134's rule)
    is still there; the Draw uses `rooted.hangRun`.
  - Tested in background Blender only (`tests/draw.py`, also a run that turns from round the head to
    the plane, Freehand and Anchors). **Not tried by hand in a window.** To check it by hand: from the
    side, draw a mohawk fin upright from the top (Anchors: click on the scalp, then in the air above),
    orbit to the front (it should stand straight up, not curl). From the front, draw a lock from the
    side of the head that hangs and turns in under the jaw, orbit to the side (it should hang round the
    head). From the front, draw a lock that leaves the side of the head and sweeps out past the head's
    outline: while inside the outline it bends round, and as it crosses, the whole lock should flatten
    onto the plane facing you.
- **Snapping when moving anchors** (1.2.152): the drag in Select, G (and E's extrude) and the gizmo's move snap as
  Blender's own move of mesh vertices does, from the scene's snapping settings (the magnet in the 3D View's header,
  Shift+Tab, and its Snap To / Snap Base pop-over).
  - The magnet on: every move snaps. Ctrl held during the move turns it the other way (on while held with the
    magnet off). Snap To's Affect > Move must be on (it is by default). R and S do not snap (they keep Ctrl's 5° and
    0.1 steps).
  - **Vertex**: the vertices of every mesh shown in the viewport (the head, the hair cap, a reference mesh, any
    other) and the other Hair Shapes anchors. **Edge**: the meshes' edges, at the point under the cursor.
    **Face Project** ("Face" in the list): the surface under the cursor. **Face Nearest**: the surface point
    nearest to where the move puts the anchor. **Edge Center**, **Face Center**, **Origin** too. **Increment**:
    steps of the view's grid (a power of ten of about 20 px, as G's Ctrl steps before), from where the move began;
    with Absolute Grid Snap (or **Grid**) the world's grid at that step. Volume and Edge Perpendicular are not
    followed.
  - A vertex or an edge counts within 30 px of the cursor (Blender's own distance); one hidden behind a mesh is
    passed over, unless Blender's X-Ray is on. A vertex wins over an edge, an edge over the face under the cursor;
    Increment applies when nothing else is in reach. The meshes the add-on builds itself (the live walls, the built
    lock meshes) are not snapped to.
  - Snap Base: Closest (the moved anchor nearest to the target), Active (the anchor under the cursor in a drag; the
    one selected last in G), Median and Center (their middle).
  - A move locked to an axis (G then X, or the gizmo's arrow) stays on it: the anchor goes as far along the axis as
    the target. A small circle marks the target while the move snaps.
  - Ctrl in G used to give the grid steps whatever the magnet said: with the default settings (magnet off, Snap To
    Increment) it still does; with the magnet on, Ctrl now turns snapping off, as in Blender.
  - Tested in background Blender (`tests/move.py`) with a stand-in 3D View (a perspective camera's projection
    matrix) on a made-up ball head, a hair cap and a box beside it: each element above in a drag, Ctrl both ways,
    a vertex hidden behind the head, G free and along X, the gizmo's view handle. **Not tried by hand in a
    window.** To check it: turn the magnet on, Snap To Vertex, drag an anchor near a corner of a mesh (it should
    jump onto it and show a small circle), hold Ctrl (it should follow the cursor again); Snap To Face Project and
    drag over the head; press G then X with Vertex on and move near a vertex.
- **Dragging goes under the cursor** (1.2.154), as moving a vertex in Blender: the drag in Select (and the right
  button's new anchor), G and the gizmo's view handle.
  - What was wrong, measured with a stand-in view before the change: a plain anchor already followed the cursor
    exactly (0.00 px). A dragged **root** was put where the cursor itself pointed, not at the offset it was grabbed
    at (a jump of 3 px in the test, up to the 10 px pick radius), and once the cursor left the head it stayed on the
    outline while the cursor went on (150-160 px off). With **Drag on Head** on, every other anchor was pulled back to
    the distance it had from the head, up to 150 px away from the cursor (and G the same).
  - Now every anchor that is not a root moves on the plane facing the view through where it started: the anchor
    clicked stays at its offset to the cursor (within 0.01 px in the test, from five views, over the head or away
    from it), with no jump at the start and never onto the head. Several selected anchors keep their offsets.
  - A root slides over the scalp (the Hair cap, else the head) at the height it had, under its own place on screen:
    the clicked root stays at its offset to the cursor while the cursor is over the scalp (0.02 px), aimed past the
    scalp's edge it stops on the edge, off the head on its outline. Several roots each go under their own place.
  - During the drag, as in G: **X / Y / Z** lock an axis through where the clicked anchor started (again: the
    anchors' own axes, again: free), **Shift+X / Y / Z** the plane of the other two, digits type a distance in the
    project's units (with no axis: along X), **Enter** or the release confirms, **Esc** or the right button puts
    everything back. Ctrl snaps (1.2.152). Shift still slides one anchor along the curve under the cursor, Alt still
    slides them over the head.
  - **Drag on Head** is read no more (it changed nothing a person wanted once roots hold to the scalp).
  - Tested in background Blender (`tests/move.py`): from the front, 45 degrees from above, the side, behind from
    below and 55 degrees from above, a middle anchor, a tip and a root dragged away from the head, across its middle
    and the other way, each step measured on screen; offsets of three anchors, X, a typed 0.02, Esc; G and the
    gizmo's view handle. **Not tried by hand in a window.** To check it: drag an anchor of a curve standing off the
    head across the head (it should stay under the cursor, not drop onto the head); drag a root over the scalp and
    out past the hairline (it should stop on the hairline); start dragging, press X, type 0.01, Enter.
- **Roots stay on the scalp** (1.2.155), whatever moves them. A root (the first anchor of a hair curve) goes on the
  scene's Hair cap (one made for this head), else on the head, shown or hidden, at the height it had over it (at most
  what a click lifts it, or the Distance from Head when more).
  - While moving: the drag, G and the gizmo's view handle slide it under its place on screen (1.2.154); an axis, a
    typed value, the gizmo's arrows, **R**, **S** and the gizmo's ring and boxes put it over the scalp's point
    nearest to where the move takes it, at every step. A snapped root does the same after the snap. Aimed past the
    cap's edge, it stops on the edge.
  - After any other change: every save of the project compares the roots with where they stood when the project was
    last read or saved; a root that moved and now stands off the scalp (under it, past its edge or higher than a
    drawn root) goes back over the scalp's nearest point, at the height it had before. Every tool that changes the
    project saves it this way; tested with Snap to Mirror Plane, the gizmo run from Python (as Adjust Last Operation
    runs it) and a change made from Python then saved (`session.save_project`). The brushes, Smooth and Even Out
    were not tested on their own (Even Out leaves the curve ends where they are).
  - **Reverse**: the old tip becomes the root; when it is off the scalp it moves onto the scalp's nearest point (at
    most a drawn root's height over it); the old root, now the tip, stays where it is.
  - **Apply Symmetry**: a mirrored root off the scalp (a head that is not quite even) moves onto it. **Duplicate**:
    the copy starts on the original (on the scalp) and G slides it over the scalp.
  - A root that does not move stays where it is: an older file with roots off the scalp opens unchanged, and a
    root moves onto the scalp only when it is next moved. Curves made new (drawn, or from Python's `S.curve`) are
    left as they are made.
  - From Python: `hold.hold_moved(root, P)` (what the save runs), `hold.hold_these(context, root, P, anchors)`,
    `hold.scalp_ground(scene, root, P)`.
  - Cost: 0.04 ms a save when no root moved, under 1 ms when one did (17 curves in the test).
  - Tested in background Blender (`tests/move.py`, the ball head, its cap and the box): G along X typed 1 m (on the
    cap's edge, also after confirming), R, S, the gizmo's ring and box on a whole curve, a root snapped to the box's
    corner, the gizmo run from Python (a move, a turn, a scale), Snap to Mirror Plane on a side root (inside the
    head, then on the scalp), a root moved from Python and saved (on the edge), an older root off the scalp (kept
    when read again and saved, held once moved 1 mm), Reverse, Apply Symmetry, Duplicate then G, and a drag with the
    head and the cap hidden. **Not tried by hand in a window.** To check it: select a whole curve and press R, then
    S (its root should stay on the scalp); press G, X, type 1, Enter on a root (it should stop on the hairline);
    Reverse a curve whose tip hangs below the hairline (the new root should go onto the scalp); hide the head and
    drag a root.
- **Drag on Head is gone** (1.2.156) from the Viewport tab and from the pie with nothing selected (its slot is empty).
  Its property, `Scene.hairmesh.drag_on_head`, stays registered so older files and scripts that set it still load;
  it does nothing since 1.2.154 (a drag moves on the plane facing the view, a root slides over the scalp). To slide
  anchors over the head, hold Alt during the drag or G, as before.
  - Tested in background Blender (`tests/panels.py`): the Viewport tab drawn into a stand-in layout that records the
    properties shows Live Preview and not Drag on Head; the pie with nothing selected has no Drag on Head; the
    property can still be set. **Not tried by hand in a window.** To check it: open the Hair tab's 3 Draw: Viewport
    panel (no Drag on Head row) and the Shift+right-click pie with nothing selected.
- **A renamed head keeps its cap** (1.2.160). The Draw and the roots held at a save (`heads.scene_cap`), and Make and
  Fit Hair Cap, used the Hair cap only when its `hs_cap_of` tag named the project's head, so renaming the head after
  Make or Fit Hair Cap put roots back on the skin, and a different head given the old name took the first head's
  cap. Now `heads.cap_of(cap, head)` goes by what ties the cap first: parented to the head or with a Surface Deform
  or Shrinkwrap onto it, it is the head's, whatever its tag says; tied only to other meshes and tagged, it is not;
  else the tag, as before (an untagged cap, the person's own, is used). The cap is only read: nothing is retagged,
  renamed, shown or edited. Make and Fit Hair Cap replace (delete or hide) the old Hair cap only when it is this
  head's by both its tag and its ties (`_replaced_cap`): tagged with the head's name and tied to no mesh but the head.
  A cap whose tag names another head, or which is tied to any other mesh (even when also tied to this head, say
  parented to it with a Shrinkwrap onto another), is left as it was and the report says so.
  - Tested in background Blender (`tests/cap_owner.py`, a ball head and a cap made the add-on's way): with the head
    renamed and the cap disabled in viewports, the ground, the Draw's rules, the Draw operator and a root held at a
    save all put a root aimed at the forehead on the cap's edge, before and after a save and reload, and neither
    object changed; with another head given the old name its roots stay on it and Fit Hair Cap leaves the first
    cap alone; a cap tagged and tied to this head but also to another mesh (Surface Deform or Shrinkwrap on another,
    or parented to another and bound to this one) is not replaced, and Make Hair Cap keeps it; a table of `cap_of`
    cases. **Not tried by hand in a window.** To check it: Make Hair Cap, rename the
    head, draw a hair whose root starts on the forehead (it should go to the hairline).
- **Root On Cap, Length Off Head** (1.2.163, from code). `placement=dict(cap=cap, root_on_cap=True, ...)` in
  `S.flow_group`, and `root_on_cap=True` in `S.reference_path`, `S.place_flow` and `S.place_sheet`, root a lock on the
  cap and keep its length `off_skin` off the head's skin. A lock that starts below the hairline is bridged up to the
  cap along the skin. Ties and the default placement are unchanged. See Measure from Cap in section 4.
- **Lead In** (1.2.171, from code). `lead_in=0.003` (with `rise=0`) in `S.reference_path`, `S.place_flow`,
  `S.place_sheet` and `flow_group`'s `placement=` roots a stroke on the surface under its first point and bends
  up into the trace over that radius, every traced point kept. It is for hair traced high beside a part. Root
  Rise and the default are unchanged. See Lead In under Measure from Cap in section 4.
- **Freehand** (the Draw page's mode): drag a stroke from the root, and the release makes the curve.
  - **Simplify > Keep All** (1.2.68) keeps every sampled point as an anchor, including the extra
    samples at steep edges. Use it for a precise trace. Even the lowest By Tolerance setting fits a
    polyline and can lose a shallow bend. Keep All can give you a lot of anchors on a long stroke.
  - **Distance from Head** lifts the curve off the head. **Root Rise** starts it on the head instead
    and lifts it to the full distance over that length, so the roots sit on the scalp with no gap
    under them. Without it the roots float at the full distance and a crack shows down a part.
  - **Project On Reference**, with a mesh of the hairstyle placed on the head (a sculpt or a generated
    model): pick it in the Reference field under Project On.
    - Strokes land on it from any view, and the curve goes Depth under its surface, so the shapes keep the
      reference's volume: a domed fringe, hair rising into a bun, a lock that hangs and curls. Draw the top
      of the head (the part, the crown) from above (Numpad 7): from the front, the top behind the forehead's
      curve is out of sight, and a stroke there lands on the curve. (Before 1.2.31 a stroke from a top or
      other orthographic view could slip through a seam of the reference and put its root on the face.)
    - Root Rise starts the curve on the head under the reference and eases it up to that depth. No point goes
      deeper than the head, so where the reference's hair is thin (a hairline, a part) the curve lies on the skin.
      The curve gets an anchor where the rise ends, so it rises over that length and no further (without it,
      By Tolerance kept no point there and a 1 % rise spread over 3 cm or more). At a part in thick hair keep
      it about 1 %: the hair then stands at nearly its full thickness right beside the part. With 3 % (1 cm)
      in hair 3 cm thick, a notch ran along the part and showed in the outline from the front and from behind.
    - Where the surface turns away from the view (the top of the head seen from behind or from the side),
      a few pixels of the stroke cover centimetres of it. The stroke takes extra samples there, so a stroke
      that starts on the outline still rises over Root Rise, not over the 2-3 cm to its next sample (before
      1.2.32 the Back drawn from behind climbed from the scalp that far, under the Sides' edge: from behind,
      a crease along the crown).
    - **Max Height** keeps the curve from climbing onto what stands out of the hair: a bun, a bow, a
      ponytail. Where the reference stands higher over the head than that, the stroke passes under it at
      Max Height, along the ray under the cursor, so hair drawn into a bun runs down the side of the head to
      its foot instead of ending on the bun's top. Set it to the hair's own thickness over the head (7 %,
      2.5 cm, for hair 2.5 cm thick on top: the curves then lie 2.2 to 2.5 cm out at Depth 1 %); 0 is no
      limit. Beside a bun keep it near that thickness: a higher one lets a stroke bridge the dip between
      the head's hair and the bun at that height, a flap that shows from behind (hair 3 cm thick: 12 %
      bridged it, 10 % passed under).
    - The reference can stay hidden while you draw (its eye off), so the curves show over the picture.
      A static reference can also live in a disabled collection. Blender may leave its world matrix
      at identity when the file reopens. Since 1.2.69 projection uses the saved object transforms
      in that case. Keep animated or constrained references evaluated.
    - **Through Reference** (1.2.72) places the stroke between the first and last surfaces under
      the cursor. For a hanging lock seen against empty space, set Depth and Max Height to 0.
      Draw at 10%, 50% and 90% for front, middle and back layers. The distance between layers
      follows the thickness of the sculpt down to its tip. Depth still moves each layer toward
      the head afterwards. A constant Depth on its own can pull a hanging lock sideways.
      - Check the profile. If the head or another lock lies behind the stroke, the last surface
        can belong to that object on the same mesh. Change view there, or trace the front with
        Through Reference at 0%. A sheet with only one surface gives the same stroke at every setting.
      - In code use `S.reference_path(mesh, rays, through=0.5)` for the middle. The fraction runs
        from 0 to 1. All samples are kept.
    - **Depth Slope** (1.2.79) helps when the cursor goes just past the silhouette of a lock
      and lands on the other side of the model. At 1, a step of 2 mm across the view can go at
      most 2 mm farther away. It works from both ends before smoothing and can bring a stray
      endpoint forward. Zero leaves depth unrestricted. In code try
      `S.reference_path(mesh, rays, depth_slope=1., smooth_depth=4)`. Check from the side.
      Raise the slope or leave it off where a lock really turns away from the viewer.
    - **Smooth Depth** (1.2.73) eases jumps between ridges of a sculpt. Check a long lock from
      the side after tracing from the front. A stroke that looks smooth from the front can have a
      sharp fold in profile where it crossed a groove. Try 4–8 passes, or
      `S.reference_path(mesh, rays, smooth_depth=6)`. Each sample stays on its viewing ray, both
      ends stay fixed, and Depth and Root Rise follow. Use Keep All to retain every anchor.
      A whole stretch on the wrong surface still needs tracing from another angle.
    - **View Clearance** (1.2.74, with Max Height off) fits loose hair over a shoulder when the
      reference bust differs from the head. Draw from the front for hair in front of the shoulder,
      from behind for hair down the back. A stroke crossing the bust moves towards the viewer and
      starts turning before it reaches the shoulder. Try 2–3% with Depth 0, or use
      `S.reference_path(mesh, rays, clearance=.01)` for 10 mm. Depth and Root Rise act afterwards.
      Use a view where the lock belongs in front of everything it crosses. Keep this off under a
      tie or on a part. Check from below for strands slipping under an open rim. Keep Out Of Head
      only handles small intrusions and cannot decide which side of a shoulder the lock belongs on.
      - Since 1.2.80 a stroke can follow the edge of an open bust even where a ray misses
        the head entirely. View Clearance holds the lock in front of the lip for two clearance
        distances across the view and eases away by four. Reduce the clearance if a nearby
        opening lifts an unrelated lock. Check the silhouette from the side and underneath.
      - As of 1.2.79, applying Depth to a cleared stroke beyond an open rim keeps the stroke
        on the visible side even if the nearest triangle faces away.
      - When the reference disappears behind an open edge, keep tracing the turn past that edge.
        Since 1.2.76 the transition follows the stroke's distance across the view. A sudden jump in
        depth no longer uses up the transition while the cursor has barely moved. When the first
        hit is the inside of an open bust, the tool looks for the near lip within four clearance
        distances. Check the result from the side and below.
    - **Measure from Cap** (1.2.70, with a Hair cap set) takes Depth, Root Rise and Max Height from
      the scalp. Use it along the sides of a pullback. Measured from the head, strokes behind an ear
      can climb over its rim and bulge sideways. A 7–10 mm Max Height measured from the cap kept
      them behind it. Check the rear three-quarter view, where a gap between the nape and back shows
      most clearly. Overlap those sections by a wall or two. From code use `S.reference_path(..., cap=cap)`.
      A lock can start on the cap and fall past the hairline. Since 1.2.88 the open edge still
      catches roots but no longer pulls free tips back to the cap. Measure from the head instead
      when the length needs to follow the cheek. Check both views, especially below the ear.
      - **Measured from the cap the ear does not exist** (1.2.114). Behind an ear the hairline runs
        in the crease where the ear joins the head. A stroke rooted there rises to its full height
        within Root Rise of its root, sideways, out through the ear. Observed on hair15 (strokes
        from `S.reference_path(ref, rays, depth=0.003, rise=0.004, max_height=..., cap=cap)`):
        behind one ear 1 curve of 17 ran under the ear's skin for 8 mm, 1.3 mm deep; behind the
        other 5 curves of 18 did, for 58 mm in all, up to 2.3 mm deep, and so did the walls between
        them. Grown, the hair lay on the ear's rim like a dark brush, and `report` counted nothing
        (section 7 says why, and how to check for it).
      - Since 1.2.114 such a stroke **stays down longer**. Project On Reference, `S.reference_path`,
        `S.place_flow`, `S.place_sheet` and `flow_group(placement=)` look at the course of the
        curve the stroke makes. If it goes more than 0.3 mm under the skin of the project's head
        (the head, whatever the distances are measured from), that stroke gets a longer Root Rise:
        the least that takes its curve out of the skin, plus a tenth. The stroke then lies on the
        cap until it is past the ear and lifts further up. A stroke that is clear comes out exactly
        as before, and so does one with no Root Rise.
        - It is on by default: a stroke through the head is never what was asked for, and a clear
          stroke is not changed. Turn it off with `clear_head=False` (in `placement=` too), or in
          the Draw page with **Stay Out Of Head** (under Root Rise, with Project On Reference).
        - The rise is lengthened to half the stroke's length at most, and only while the stroke
          stays within 3 cm of the surface it rises from. The first 2 mm at the root lie at the
          cap and are not judged. When no rise within that limit clears the stroke, it is placed
          as asked and a line is printed (by hand: the stroke's message says so). A tail that
          hangs free and goes through a shoulder is such a stroke: that is for Rest On Body.
        - To learn what was done, pass `report=[]` to `S.reference_path` or `S.place_flow`. It
          gets one dict a stroke: `asked` and `rise` (the Root Rise asked for and the one used),
          `through` (how deep the curve went under the skin as asked) and `left` (how deep it
          still goes; 0 is clear). All in metres. By hand, the stroke's message gives the rise.
        - **Neighbours:** a stroke that stays down beside one that rises at once leaves the wall
          between them standing on edge, and that wall can cut the ear. `S.place_sheet(lines,
          closed=False, segs=3, cap=cap, rise=..., depth=...)` takes the lines of one sheet in
          order across and returns `(lines, report)`. Beside each stroke that got a longer rise,
          a wall that goes under the skin has the stroke with the shorter rise lengthened, as far
          as its neighbour's rise at most. Walls between strokes that kept their rise are not
          looked at. The report has `rises`, `rises_walls`, `rise_max`, `moved_max`, `through`,
          `walls_through` and `lines` (the dict of each stroke); `flow_group` puts the first six
          in its own report.
        - Strokes that are already placed (traced one by one with `S.reference_path`) can be
          placed again as a sheet: `S.place_sheet(strokes, cap=cap, rise=0.004, depth=0)`, with
          the rise they were traced with. Depth 0 leaves a placed stroke where it is, except its
          root, which goes to the cap's closest point.
        - Run on hair15's strokes and meshes exported from the scene, in a new project in
          background Blender (1.2.114): `S.place_sheet` gave 1 of 17 strokes behind one ear a rise
          of 17 mm, and 5 of 18 behind the other rises of 18 to 34 mm. The farthest point moved
          2.7 and 7.3 mm, roots up to 0.6 mm, and the other 29 strokes came out identical to
          placement without the check. `S.through_head(..., deep=0)` then found no curve and no
          wall under the skin. Each sheet took about half a second. This was not run in the scene
          itself, and no hair was grown or rendered from those strokes. The interactive stroke
          (Stay Out Of Head) runs the same search. It is tested through the stroke's scripted
          form on a made-up head (`tests/through.py`), not drawn by hand in a viewport.
    - **Root On Cap, Length Off Head** (1.2.163, from code only; no panel yet) is for a lock that hangs
      past the hairline: blades on a cheek, a sideburn, the hem of a fringe, hair along an ear. Neither
      measure above suits such a lock:
      - Measured from the head (no `cap=`), the root is wherever the trace begins. On a fitted bust,
        two cheek blades rooted 55–63 mm below the cap.
      - Measured from the cap, the first Root Rise flies sideways to the cap's rim, and the rest of
        the length stays where the sculpt lies. On that bust it was up to 5–6 mm inside the head's
        cheek, because the sculpt's face is smaller than the head's.
      - Depth and Max Height from the cap also miss the ear.
      ```python
      # a lock traced off a sculpt: the whole group at once
      info = S.flow_group(sculpt, "Cheek R", faces=faces, keep_all=True,
                          placement=dict(cap=cap, root_on_cap=True, rise=0.008, depth=0., off_skin=0.001))
      # one stroke traced on a reference, a scalp section
      rep = []
      pts = S.reference_path(ref, rays, cap=cap, root_on_cap=True, depth=0.002, smooth_depth=4,
                             rise=0.004, max_height=0.018, report=rep)
      # lines you already have: one, or several in order across a sheet
      pts = S.place_flow(line, cap=cap, root_on_cap=True, rise=0.008, report=rep)
      lines, rep = S.place_sheet(lines, cap=cap, root_on_cap=True, rise=0.008)
      ```
      - **Length.** Depth, Deeper at Tip and Max Height are measured from the project's head (the copy
        Check Through Head judges), not from the cap. Every point is kept at least `off_skin` (default
        1 mm) off the head's skin. A point under the skin or nearer than that goes out along the skin's
        normal, and its neighbours ease out with it. The curve's course between points is checked too,
        not only the points. No traced point is dropped, added or reordered. Points that already stand
        clear stay where they were traced, except inside that easing.
      - **Tight creases** (1.2.169): by an ear, and where an ear joins the head.
        - In a crease narrower than twice `off_skin` a point goes half way across it, and a point already
          there stays. Before, a point pushed off one wall landed by the other, and the next pass pushed it
          back.
        - The points under the skin come out together. Alone, each goes to the skin nearest to it. Beside
          an ear two neighbours can lie nearest to different walls: one went out over the ear's foot, the
          next under it, and the step between them went through the ear. A point can now also come out the
          way its neighbours come out, on past the far wall of a crease or over the ear. Each line takes
          the ways whose straight steps stay out of the skin (deeper than a quarter of `off_skin` counts),
          then the fewest points moved off their nearest way, then the steps nearest the traced ones.
        - The check of the course keeps its best round, not its last. A round counts as better only when
          the course goes less deep under the skin.
        - Mending a wall never takes either line deeper under the skin. Before, two neighbours on either
          side of an ear had their wall through it, and pushing them out of it left steps of a centimetre
          through the ear.
        - Still no traced point is dropped, added or reordered.
      - **Root.** The root goes on the cap. How depends on `bridge`:
        - `"AUTO"` (the default) decides per line:
          - A line whose first point lies over the cap is drawn down onto it over Root Rise (0: twice
            its height). Over the cap means within 45° of the cap's normal at its closest point, or
            within 2 mm of the cap.
          - A line whose first point lies beside or below the cap gets a **bridge**. The bridge is a run
            of points from the cap's closest point up to the line's first point, at most 2 mm apart and
            `off_skin` off the skin. It is drawn taut over the head and turns over its last 12 mm, so
            it arrives the way the line runs.
        - `"ALWAYS"` bridges every line. `"NEVER"` draws every line down.
        - `lean` (0–1) moves the root toward where the line points back to.
      - **Group.** In `flow_group` and `place_sheet`, the bridged roots are set out as one row along the
        cap's rim. They keep each sheet's order and stay at least `root_gap` apart, so Convert keeps
        every root. If a wall between two neighbouring lines goes under the skin, its two lines are
        pushed out together. `tie=` cannot be used with it (a `ValueError`).
      - **Report.** Pass `report=[]` to `reference_path` or `place_flow` to get one dict per line:
        - `root`: "rise" or "bridge";
        - `root_from`: how far the first point lay from the root;
        - `side`: degrees off the cap's normal;
        - `rise`, `bridge` and `bridge_points`;
        - `straight`: no way over the head was found, so the bridge is straight and kept off the skin;
        - `pushed`: the furthest any point moved off the skin;
        - `left`: how deep the course still goes under the skin past its first 2 mm (0 is clear).

        `flow_group` and `place_sheet` report the group as a whole: `bridged`, `bridge_max`,
        `root_from_max`, `roots_row` (roots moved along the rim), `walls_mended`, `through` and
        `walls_through`. All lengths are in world units.
      - **Tests.** `tests/cap_root.py` runs in background Blender on a made-up head: a ball with an ear
        and a cap open below the hairline. It checks:
        - a cheek blade traced 5 mm inside the head is bridged onto the rim, keeps every point and
          stays off the skin;
        - a scalp line is drawn down under its first point and is unchanged past Root Rise;
        - a line along the ear has nothing left under the skin;
        - an eight-line group gets a row of roots on the rim and keeps every root after Convert;
        - in a crease narrower than twice the distance a point lies half way across (1.2.169);
        - a five-line sheet traced 1 mm inside the head past a plate that leans out from a foot half a
          mm off the head: no point left under the skin, no step through the plate, and no curve or wall
          through the head (1.2.169; 1.2.167 failed all three);
        - Max Height is measured from the head;
        - the errors.
      - **Results on a fitted bust's face locks** (background Blender, its own traces, Check Through Head
        and the converted meshes; nothing grown or rendered):
        - Two cheek blades: roots that lay 55–63 mm below the cap went onto its rim, with bridges of up
          to 68 mm. Nothing is under the skin (it was 0.16 mm). Converted roots 36/36 and 45/46 (they
          were 36/36 and 42/46). The furthest push was 4.1 mm.
        - A sideburn by the ear: roots on the cap (they lay up to 4.7 mm off it). Through-head
          stretches fell from 11 to 8, and the deepest from 1.7 to 1.2 mm. They are left in the ear
          crease (see Limits).
        - 1.2.169, the seven face locks from one set of earlier traces, placed with Root On Cap in one
          file: the sideburn's through-head stretches fell from 7 to 1 (1.1 mm deep), and the converted
          mesh's deepest vertex under the skin from 1.1 to 0.5 mm. The sideburn ran down a crease over a
          lump in front of the ear, which closes where the lump joins the head. Two of its lines now go
          over the lump, up to 10 mm off the head. The cheek blades, the crown's steps and their return
          came out exactly as with 1.2.167, roots included.
        - Four steps of a lock that starts on the crown: no point under the skin deeper than 0.2 mm, and
          more roots kept (76/84, 61/66, 63/68, 16/16 against 70, 45, 50 and 16).
        - Five fringe locks whose roots were already on the cap: the one with stretches through the
          head (3, up to 0.9 mm) came out clear. The others were clear before, and now get bridges of
          19–47 mm down the forehead skin from the rim to where their trace begins. That changes how
          they look, so keep the old placement for locks that are already clear.
        - The traced points were all kept: every line has them, in order, plus its bridge's.
      - **Limits:**
        - A bridge follows the head's skin and nothing else. It can cross skin that has hair over it,
          and it cannot go under an overhang the head has no faces for.
        - In a crease narrower than twice `off_skin` (between an ear and the head) there is no room
          for the full distance on both sides: the hair lies half way across, nearer both sides than
          `off_skin`. Where the crease closes, as where an ear joins the head, a line goes over the ear
          or under it with its neighbours. It can stand a centimetre off the head there, and a line
          with no clear way left still has a step through it (one curve, 1.1 mm deep, on the bust's
          sideburn). `left` and `through` count what is left. Check those locks with Check Through Head,
          and draw them a little higher or with a smaller `off_skin`.
        - A head made of shells that overlap, or with a hollow inside it (an ear canal), has open space
          inside it as far as the skin can tell. A line can be set there, and Check Through Head does not
          see it either. Look at such places in the viewport.
        - Convert can lose a root where several sheets' bridges run up together from one corner of the
          rim (1 of 38 on a cheek blade), and where two sheets of a lock meet in the trace itself (the
          crown's steps). Neither comes from placement: the same lines unplaced lose as many or more.
        - Walls are mended only between neighbouring lines of one sheet.
        - Roots on the rim are kept apart, but a root drawn down over the cap is not moved along it
          (Root Gap's spread does that, as before).
        - Max Height and Depth come from the head in this mode. A section that needs them from the cap
          (behind an ear) is the stroke-by-stroke Measure from Cap above.
        - Tracing a lock off a sculpt of about 2 million faces took over 2 GB of memory in background
          Blender, whatever the placement.
    - **Lead In** (1.2.171, from code only; no panel yet) roots a stroke traced high over the scalp beside a
      part without pulling the trace down. Root Rise eases the whole height in over its length, so a trace
      25 mm over the cap beside a part falls to its root within the first 3–4 mm. Left and right sides then
      make a slot about 8 mm wide and 25 mm deep, with a raised bank either side of a dark groove, and the
      part reads as a black seam. Lead In instead:
      - puts the root on the surface right under the first traced point (the cap's closest point with
        `cap=`, else the head's);
      - runs the curve straight up from the root, and bends it over a quarter round of radius `lead_in`
        into the trace, so it arrives along the trace;
      - keeps every traced point. Points within the radius of the trace's start go down onto the bend, by
        the radius at most. Every point past it is exactly as traced, with Depth, Deeper at Tip, Max
        Height and Smooth Depth applied as before.
      ```python
      rep = []
      pts = S.reference_path(ref, rays, depth=0.002, max_height=0.03, cap=cap, smooth_depth=4,
                             lead_in=0.003, report=rep)            # rise stays 0
      pts = S.place_flow(line, depth=0.002, cap=cap, lead_in=0.003, report=rep)
      lines, info = S.place_sheet(lines, depth=0.002, cap=cap, lead_in=0.003)
      info = S.flow_group(sculpt, "Crown L", faces=faces, keep_all=True,
                          placement=dict(cap=cap, depth=0.002, lead_in=0.003))
      ```
      - **Radius.** 2–4 mm gives the shallow, rounded notch a real part shows. The radius used is at most
        half the trace's height at its start and a quarter of the trace's length. On hair 4 mm thick a
        3 mm Lead In bends over 2 mm, so it works the same on low and high hair. 0 (the default) is off:
        every stroke is placed exactly as before.
      - **Part width.** The roots are as far apart as the two sides' first traced points, measured on
        the cap. Rays starting ±0.7 mm either side of the part line give roots about 1.1 mm apart on a
        high crown. To widen the line of scalp, start the rays further out. Nothing is moved across.
      - **Settings it refuses** (`ValueError`): with `rise` (Lead In replaces it), with `root_on_cap`, or
        outside 0–0.05. In `place_sheet`, a Root On Cap setting (`off_skin`, `bridge`, `lean`,
        `root_gap`) with it raises a `TypeError`.
      - **Report.** One dict per stroke:
        - `root`: "lead_in";
        - `radius`, and `lead` (the straight way up);
        - `added` (points added on the way up and on the bend);
        - `lowered` and `lowered_max` (traced points moved onto the bend, and how far);
        - `root_from` (the first point's height over the surface);
        - `skipped`: why no lead was made (the first point already lies on the surface, or off it), or
          None;
        - `left`: how deep the way up and the bend go under the head's skin (0 is clear).

        `place_sheet` and `flow_group` add `moved_max`, `through` and `lead_in` (lines given a lead). They
        report `rises`, `rise_max` and `walls_through` as 0: walls are not looked at, so run
        `S.through_head()` on the built groups.
      - **Tests.** `tests/lead_in.py` runs in background Blender on a made-up head: a ball with a cap 0.3 mm
        off it, and sculpts 25 mm and 4 mm off it. It checks:
        - `lead_in=0` is unchanged, with and without Root Rise;
        - the root is on the cap under the first point;
        - every point past the radius is identical to the trace, and none goes down more than the radius;
        - nothing on the way up rises over the trace's height, the height never dips, and no turn exceeds
          25°;
        - the hair stands over 90 % of its height 1–6 mm out from the part, where Root Rise had it at
          3.5–21 mm of 25;
        - strokes either side of 1.4 mm and 10 mm parts stay on their own sides, mirror images;
        - on hair 4 mm thick the radius is held to half the height;
        - `place_flow`, `place_sheet` and `flow_group(placement=)` work (a four-line group's roots are all
          on the cap), and the errors are raised.

        The test peaks at about 350 MB.
      - **Results offline** on a high wig's four crown and back sweep sheets: 115 strokes traced 6–28 mm
        over the cap at a 1.4 mm part, rebuilt from their placed Root Rise strokes and replayed in plain
        Python with a 3 mm Lead In. Nothing was run in the scene, grown or rendered.
        - Every traced point was kept. One or two per stroke went down onto the bend, by 3 mm at most.
          5–12 points were added per stroke.
        - Roots: 0.0 mm off the cap.
        - Where the hair stands within 3 mm of its height: median 4.8–6.5 mm out from the root with Root
          Rise, 1.2–1.5 mm with Lead In.
        - Sharpest turn of the curve near the root: median 16–17° with Root Rise, 6–7.5° with Lead In.
          Worst case: 24–34° with Root Rise, 10–20° with Lead In.
        - No point of a lead or its curve rose over its trace's own highest point.
        - Caveat: the traces within 8 mm of each root are estimated from the Root Rise strokes, up to 3 mm
          off. Past that they are exact.
      - **Limits:**
        - The way up is straight. Between the two sides it leaves a slot as wide as the part, all the way
          down to the scalp. That is a thin line of scalp, not a V, but the sides' walls and strands must
          not be fatter than the part, or they meet across it.
        - The lead is not checked against neighbouring strokes' walls. `left` checks only the head's skin.
        - A stroke whose first point lies on the surface (thin hair at a hairline) gets no lead, and is
          placed as with no Root Rise.
        - `flow_group`'s `root_gap` spread still moves roots nearer each other than `root_gap` after
          placement. Roots under their own first points are seldom that near.
        - Lead In is for strokes that begin high: a part, a crown. A lock that hangs past the hairline
          wants Root On Cap.
    - Draw each section on the reference, about 1 % deep (3.6 mm on a life-size head), and give its strands
      Volume (Combed has it): they fill the hair's thickness down to the head. Draw a layer under it on the
      Head only where the hair underneath flows another way.
    - A generated reference is often smoother and lower than the hair in its pictures. Render it from the
      pictures' cameras and compare the outlines before you draw. Where the pictures stand higher, set the
      Depth below 0 (1.2.35): the curve then lies that far over the reference. On hair2 the pictures' top
      stood 3-8 mm over the reference from the hairline to the crown. With the Sides' strokes there at
      Depth 0 to -0.8 % instead of 1 %, the top outline came within 1-3 px of the pictures from the side
      and from behind; from the front it went from 17 to 10 px off on average. On the head or on a
      surface (no reference), a Depth below 0 counts as 0.
    - A section from the crown down to the nape often has to stand fuller at the top than lower down.
      **Deeper at Tip** (1.2.38, under Depth) changes the depth evenly along each stroke: the curve lies at
      Depth where the stroke starts and at Depth + Deeper at Tip where it ends. Near the tips the head
      still stops a point from going deeper than the skin. On hair2 the Back at Depth 1 % lay level with
      the Sides' rearmost strokes at the crown. From behind, their ends showed as a light band across the
      top of the Back, and from the side the Back stood up to 13 px out under the buns. At Depth 0 %,
      Deeper at Tip 2.5 % the Back lies over the Sides' ends: the band is gone apart from a thin rim, and
      the side outline is within 5 px on average. Draw a section that starts under another one's ends a
      little higher than those ends, so it covers them.
    - Give strokes on the reference and strokes on the head their own groups. In one group the wall
      between the two layers folds into a fin (the sides' top drawn on the reference from above and the
      temples on the head from the side: a bald strip at the temple). Give the layer on the head the
      Distance where it meets the layer above (hair2's temples: 3 %, against the sides' lowest curves 14 mm
      off the head; at 2 % the step showed as an edge under the crown).
    - Where one stroke takes a very different path from the next (one straight to a bun, the next out over
      the temple first and then back to it), draw one or two strokes in between. The wall between two such
      strokes twists, and its hair splits into cords that stand off the rest: ridges over the crown, seen
      from the side. Two groups instead leave a bald strip between them.
    - Drawing the back from behind, press each stroke on the top edge of the dome (the outline of the
      head's hair) and drag down. Since 1.2.36 a stroke pressed just off the surface starts where it
      meets it. Its root goes to the scalp under the top hair's last stroke, so the back's hair is at full
      height about where the top hair ends. A stroke that starts lower lands on the back of the crown,
      its root goes to the scalp under that, and the hair climbs out behind the top hair's edge: from
      behind, a band of the top hair shows over the back's (hair2: 22 px tall with the strokes 3 px
      under the edge, 10 px with them on it). Before 1.2.36 a stroke pressed off the outline began in the
      air, on a plane through the view's pivot: a root 5 cm forward, over the head, and a torn wall.
  - Before 1.2.150, hold **Ctrl** while drawing side by side: otherwise a stroke's ends welded into the curves they
    touched. Since 1.2.150 a drawn end joins nothing (see No Weld Ends or Attach Ends below).
  - Hold **Alt** from where a lock leaves the head (a side lock at the cheekbone): the rest of the
    stroke hangs in the air, on the plane facing the view through the last point on the head (without
    Alt, since 1.2.142, it hangs round the head while it stays inside the head's outline, else lies on
    that same plane), at the
    stroke's Distance from Head. Without Alt the stroke lands on whatever the cursor passes over (the
    jaw, the neck, a shoulder). Press it before the cursor leaves the cheek: one more sample without it
    lands on the head behind the lock, becomes that last point, and the whole hanging part goes on a
    plane that much deeper (a side lock's end ends up 1 to 2 cm off).
  - A side lock is one stroke and a Profile. Draw it from the side, a little behind and below (Numpad 3,
    then orbit with the middle mouse about 25° towards the back and 9° down): the part drawn with Alt
    hangs on the plane facing that view, which brings the lock's end in towards the chin; from the plain
    side it hangs straight down past the chin. Start where the pictures' lock starts: beside the bangs'
    outer corner, or on the top of the head beside the part when the pictures show it as a band from
    there (hair2), and draw down the lock's middle, with Alt from the
    cheekbone (Distance from Head 2.2 %, Root Rise 28 %: 8 mm and 10 cm on a life-size head). Then
    D > Modifiers > Profile > Quad > Apply. Set the Radius to 8 mm at the Start, 15 in the Middle and 12
    at the End (about 3 cm wide and 1 cm thick), untick Collapse the Tip, and Convert to Curves & Walls:
    a flat lock hanging beside the face.
  - **Rotation** turns the ribbon about the lock. Which way 0 lies depends on how the stroke starts (a
    root that hooks over the hairline before it turns down turns it), so set it at the Start, Middle and
    End while you watch the preview from the front and the side: flat against the face, the lock reads
    about 3 cm wide from the side and 1 cm from the front; edge-on (90 off) it stands out from the face
    and from the side you see its thin edge, see-through. The preview and Convert to Curves & Walls
    agree since 1.2.23 (before, a tight bend near the root turned the converted lock 20 to 45° more).
    The turn is counted from the stroke's first point and carried along it, so the same numbers on a
    stroke that starts somewhere else mean something else: hair2's lock drawn again from the top of the
    head with the temple lock's 10 / 45 / 85 came out edge-on to the cheek (wide from the front, thin
    from the side); it took 85 / 120 / 170, and Radius 14 / 13 / 11 mm for the band the pictures show
    from the top down. After moving a lock's root, set its rotations again.
    To move part of a lock, drag a box over its anchors, press G and an axis (X, Y and Z are the
    model's, whatever the view; Y is towards the back) and type the distance in metres: hair2's lock
    sat 8 mm in front of the pictures' below the cheek, and G Y 0.008 in Look Through Left put it on them.
  - A lock whose end curls (a J, a ringlet), drawn on a reference mesh: Look Through the view that
    faces the curl (a curl rolling forward and in towards the chest faces the Front 45 view), Depth
    2.5 % (9 mm, the middle of a lock 18 mm thick), and Alt from where the lock leaves the shoulder: the
    curl hangs on the plane facing that view, round as you draw it. At the End, turn the Rotation a
    quarter further than in the Middle, so the curl winds around the ribbon's width as a curl does
    (hair2: 10, 45 and 85 at Start, Middle and End). Its strands: **Curled Lock**.
  - Two side locks whose curls swing the same way (both towards her right, say) are not mirror images,
    and Symmetry gives a mirror image. Draw one lock with Symmetry on and give it its Profile. On the
    modifier's sheet (D > Modifiers), **Group: <name>** is a link: it selects the group. Selection tab >
    Symmetry > **Apply Symmetry** makes the copy a curve and modifier of its own, in "<name> mirror".
    Look Through Front, click the copy's line (its group becomes the active one), drag a box over the
    curl's anchors from where the lock leaves the shoulder to the tip, then **S X -1**: the curl flips
    about its middle and, mirrored twice, swings as the first one does. **G X** moves it back until it
    joins the lock (the header shows how far). Click the line again (its curve now), D > Selection >
    **Its Modifier**, and on the Modifiers tab give the copy its own End rotation: its ribbon carries on
    from the mirrored part above (hair2: 0 against the first lock's 85 for the lock from the temple, -80
    against 170 for the lock from the top of the head). Then Convert to Curves & Walls
    on each lock's modifier; a click on a lock whose group is not the active one selects its modifier.
  - A stroke lands on the head where it passes over it; a point more than 3 % of the model size behind
    the last one (past an edge, onto the head behind an ear) doesn't count, nor, once in the air, one
    that far in front.
  - Trace a section from a view that sees all of its skin: the front (Numpad 1) for a fringe; for each
    back half, 30° round from the back towards its side and 30° above. Where the ear hides the skin
    under a stroke, the stroke lands on the ear.
  - Hair over an ear: draw it from the side, 15° above (Numpad 3, Numpad 8), with Simplify **By Count**
    at 5 anchors. A stroke landing on the ear at the closest fit follows its ridges and crumples; five
    anchors spread along the stroke ride over them. Without this cover, the back sections' lower edge
    above the ear (their roots on the hairline, the hair climbing out over the ear) shows its dark
    underside from the side.
  - Where two sections cross (the two back halves at the nape), give the one on top the larger distance.
  - Layers (an inner layer under the back hair, a cover over the ear on top): keep each layer's Root
    Rise short, about 3 % (1.2 cm on a life-size head), and the Distances close: inner about 0.8 %,
    outer 1.8 %, the cover over the ear 1.9 % (3, 6.5 and 7 mm). A high Distance over a long Root Rise
    leaves an overhang near the roots, low at the hairline and high just above it; from the side its
    underside reads as a flat black patch above the ear.
  - Keep the gaps between a section's strokes close in width where you can. Every wall gets the same
    number of guides however wide it is; Even roots (Strands, on by default) then adds guides to a
    wall more than half again as wide as the average, blended from its two edges, so the hair stays as
    thick. The blend is straight across, so where a wide wall should bulge or turn (a fringe's outer
    corners fanning out), draw one more stroke there.
- **From code** (`hs.shapes`, the same project the tool shows, so a person can carry on by hand):
```python
S = hs.shapes
S.project(head, "hair")
back = S.group("Back")                                     # a group converts to one mesh: a section
cs = [S.curve(back, pts) for pts in curves_root_to_tip]   # world points, on or 3-5 mm off the head
S.walls(cs, closed=False, segs=3, bulge=0.15)              # in order across the lock; closed: a volume lock
side = S.group("Side"); ...; S.mirror(side)                # symmetry: mirrored across the head when converted
S.convert()                                                # the ticked groups to quad meshes, confirmed
hair = S.strands(material=mat, parent=head, cap=cap,       # {group: hair}, layers on, density 1
                 clumps={"size": 0.006, "factor": 0.7, "shape": 0.8},  # real clumps, gathering at the tips
                 strays=True)                              # + "Strays <group>": loose hairs
```
- **Groups by hand (1.2.137).** Build Meshes makes one mesh per ticked group; curves and walls in no group make none.
  - **New Project** (the + beside Project) starts with **Group 1**, ticked and selected (its dialog's **Start with a
    Group**). New curves go into the group of the selection, so the curves drawn next and F's walls land in it.
    From Python (`S.project`, `bpy.ops.hairmesh.new_project(...)`) there is no Group 1, as before.
  - **Ctrl+G** (Hair Shapes tool, something selected) or **New Group from Selection** at the top of D > Selection >
    Move to Group: a new group with the selected curves (anchors stand for their curves), the walls between them
    and the selected groups. It is made inside their group when they all lie in one, else at the root level, ticked
    for Build Meshes and selected. One undo step. With nothing of the Hair Shapes selected, Ctrl+G stays Blender's.
  - The Hair Shapes Outliner's **+**: with curves or walls selected it does the same as Ctrl+G. With nothing
    selected, or only groups, it makes an empty group (inside the selected group), as before.
  - Until 1.2.151, curves drawn with nothing selected stayed in no group (since then they never do: see Curves always
    in a group below). The Build Meshes tab then says "4 curves and 3 walls in no
    group: no mesh" with **Group Them** beside it (all of them into a new group), and Build Meshes says what to do
    instead of "Tick the groups". Groups already made are never changed by this.
  - In the Outliner, Shift+click on a name adds or takes out, Ctrl+click adds or takes out too (as in Blender's
    Outliner; before 1.2.137 it replaced the selection), Ctrl+click on a group selects what is inside it. Before, a
    Shift or Ctrl let go before Blender handled the click read as not held: Blender hands a button's operator the
    window's latest input state, not the click. The operator now also counts the key's release that came in just
    after the click. There is no drag and drop of rows: Blender's panels and pop-ups take no drop. Use the row's
    Move here button, Ctrl+G, or Cut and Paste.
  - From code: `S.group_items([curve ids, wall ids or group names], name="Back")` makes the new group the same way
    and returns its id; `S.ungrouped()` lists the ids in no group, so `S.group_items(S.ungrouped())` is Group Them;
    `S.curve(None, pts)` draws a curve in no group.
  - Tested in background Blender on a made-up ball head (`tests/grouping.py`): the moves, the ticks and the selection,
    + with and without a selection, Build Meshes before and after Group Them, New Project with Group 1 and curves
    drawn into it with the Draw's scripted form, Shift and Ctrl as the row's operator reads them, and an older file
    saved and reopened (its curves in no group stay there). Blender's undo needs a window, so the undo itself was
    not run: the test checks that the operator is one undo step that saves the project once. **Not tried by hand in a
    window.** To check it by hand: New Project, draw three curves (2), F, D > Build Meshes > Build Meshes (one mesh,
    "Group 1 mesh"). Draw two more curves after Alt+A, select them, Ctrl+G, then Ctrl+Z (the curves are back in no
    group). Press O, click a curve's name, Shift+click another, Ctrl+click a third, Ctrl+click a group. Select a few
    curves and click the Outliner's +. Open a .blend made before 1.2.137 and check its groups are unchanged.
- **New paths for drawn strokes, in place (1.2.181).** `S.revise({curve: points})` gives curves that are there already
  new full paths: to move where strokes start on the scalp, or to put a new trace into them. Before, that meant
  `S.delete()`, the group, its curves and walls made again and the hair grown again, all with new ids and with every
  setting put on by hand.
  ```python
  new = {c: S.reference_path(ref, rays[c], cap=cap) for c in moved}   # each path whole, root first
  old = S.revise(new, expected=before)       # before: the paths they had when you traced; the guard is optional
  S.convert(["Side"])                        # the same mesh object is refilled, and the hair on it follows
  S.revise(old); S.convert(["Side"])         # puts it back
  ```
  - **What stays:** the ids, names, group and settings of the curves (Roundness, Smoothing, painted weights by share of
    the length), their walls with theirs, every other curve and group, the mesh object with its materials and modifiers, and
    the hair with its settings. No Grow Hair is needed. As with any conversion, UV maps and vertex groups on the
    converted mesh are lost.
  - **What changes:** every point given becomes an anchor. None is left out, moved or put on the scalp, so check the
    roots yourself. The path may have more or fewer points than before. A point that stays where one was keeps that
    anchor; the others are new anchors with new ids.
  - Curves are named by id or by name. A name that several curves have is refused; `group="Side"` looks only in that
    group, and refuses a curve outside it.
  - `expected={the same curves: points}` refuses the call when one of them was edited since those points were read.
  - **All or nothing.** Everything is checked first, and one problem refuses the whole call with the reasons for each
    curve. Refused, because something would be lost or another curve would move:
    - a curve whose points a crown, a NURBS disc, an X junction, a wall junction, a converted modifier or a lock drawn
      with widths places;
    - a curve welded to another, or with another curve's end attached to it;
    - a new path that leaves out an attached end, a point with a handle set by hand, or one of several points with
      different Smoothness.
  - A new start or end takes away the curve's Apply Symmetry mark (which copy mirrors which), as cutting an end does.
    `revise(old)` does not bring that mark back.
  - It saves once, or with the rest inside `S.batch()`. Like the other `S` calls it pushes no undo step:
    `bpy.ops.ed.undo_push(message="...")` after it (and the conversion) makes one.
  - **Tested without Blender** (`python tests/revise.py`, the model alone): more and fewer points than before, every
    point exact, kept and new anchor ids, the settings, walls, weights and other curves, each refusal above, and a
    failed computation that puts both curves back.
  - **Verified in Blender 5.3.1.** The full `tests/revise.py` suite passed in background mode on a synthetic head.
    It checked lookup by name and ID, edit guards, `batch()`, restoration of the old paths, undo and redo.
    After `convert()`, the mesh and hair objects kept their identities and settings. The hair followed the new
    path and the other group stayed unchanged. This check did not cover a production groom or manual use in a window.
- **Average keeps the wall (1.2.152).** Select two curves joined by a wall, then **Average** (Create Average Curve in
  the Walls menu, `hairmesh.average_curve`): the new middle curve M becomes part of the wall. The wall A-B is replaced by A-M and
  M-B, in the wall's group and at its place in the list, with its settings (Bulge, Flip, offsets...); its Width
  Segments are shared out between the two halves (at least one each). Build Meshes and Grow Hair then pass through M
  (Grow Hair sees the new walls and builds the section again). A Second Surface stays whole: it becomes a wall of its
  own from B to A, as Segments to Curves makes it. One undo step brings the single wall back.
  - M lies halfway on the straight line between the curves, so a bulged wall now dips to it: move M out to round the
    lock again, or set the halves' Bulge.
  - With no wall between the two curves, Average does what it did (M goes into their group: 1.2.151).
  - From code: `walls.averageThroughWalls(P, c1, c2, m)` after `walls.averageCurve(P, c1, c2, group)`; the old
    `averageCurve(P, c1, c2)` still leaves the walls alone.
  - Tested in background Blender (`tests/by_hand.py`): two curves with a wall (2 width segments, bulge 0.15) built,
    averaged and built again. Before, the anchors of M lay up to 6.5 mm off the mesh; after, 0.04 mm. Also checked:
    the halves' group, settings and selection, Grow Hair's plan, a Second Surface, the project text from before
    (what Ctrl+Z puts back) with its single wall, and two curves with no wall. **Not tried by hand in a window.**
    To check it by hand: two curves, F, D > Build Meshes > Build Meshes, Confirm; select the two curves, Average;
    Build Meshes again (the mesh follows the middle curve: move it to see); Ctrl+Z (one wall again).
- **Curves always in a group (1.2.151).** A curve made by hand never lands at the root level any more.
  - Why curves missed Group 1 before: a new curve went into the group of the *selection*, and only New Project's
    dialog (Start with a Group, on when its + is clicked) made Group 1. So a curve went to the root level whenever the
    project had no group (a project made before 1.2.137 or from Python, an imported one without groups, or New
    Project with the box unticked) and whenever nothing of a group was selected: after Alt+A, a click on nothing, the
    selected curve deleted, or a switch of project with the Project dropdown (the selection belongs to the scene, so the other
    project's ids name nothing here). The Project dropdown, its +, the Hair Shapes Project panel and Hair Studio's
    1 Setup all run the same New Project, so they behaved alike.
  - Now: a selected group, or the group of the selected item, as before; else the group of the curve drawn last;
    else the first group. A project with no group gets **Group 1** (ticked for Build Meshes, its own collection) with
    its first curve, in that curve's undo step; a drawing that ends with no curve leaves no Group 1.
  - It holds for Draw (Anchors, Lock, Freehand), Create Curve Through / Between the Anchors and Average. Curves made
    from others stay with them, in their group: Split, Segments to Curves, Duplicate, Apply Symmetry, a Lock's sides,
    crowns, X-junctions. Their walls go with them.
  - The Draw page's "New Curves Go To" shows that group ("Group 1 (made with the first curve)" when there is none
    yet); Change Group no longer offers "(root level)".
  - Older files: curves and walls in no group stay there (Build Meshes' Group Them still gathers them); selected,
    they no longer pull new curves to the root level. From code nothing changed: `S.curve(None, pts)` still draws in
    no group, `S.curve(group, pts)` and `draw_curve(group=id)` in that group; `draw_curve` without `group` now follows
    the rule above. New: `groups.homeGroup(P, selected_ids, near_curves)` (None: no group yet) and
    `ops_draw.home_group(context, P)`, which makes Group 1.
  - Tested in background Blender (`tests/by_hand.py`): a project from Python with no group, curves drawn (points and
    a Freehand stroke) with nothing selected, with another group selected, with a curve in no group selected; Curve
    Through, Curve Between and Average from curves in no group; a drawing of one point; New Project by hand with its
    selection lost; two projects switched with the Project dropdown. **Not tried by hand in a window.** To check it by
    hand: open a file whose project has no group (or untick Start with a Group in New Project), draw a curve (2):
    the Outliner (O) shows Group 1 with the curve in it. Alt+A, draw another (same group). Add a group, click it in
    the Outliner, draw (into it), Alt+A, draw (still into it). Make a second project with the + and draw there, then
    pick the first one in the Project dropdown and draw (into its own group). Ctrl+Z after the first curve takes
    Group 1 away with it.
- **No Weld Ends or Attach Ends (1.2.150).** The add-on makes real hair, not stylized meshes, so anchors no longer
  weld or attach by themselves. The Viewport tab has no Attach Ends or Weld Ends checkbox any more.
  - Dragging an anchor (Select, G, the gizmo) never lights another anchor, never opens the weld pie on the release
    and never attaches a curve end to a curve it is let go over.
  - Drawing (Anchors, Freehand, Lock) never welds a new curve's end into an anchor it falls on nor attaches it to a
    curve's body; nothing is lit under the cursor, and Ctrl no longer matters.
  - Older files: anchors already welded stay welded, and an end already attached stays attached and still slides
    along its curve when dragged (dragged away from it, it comes off, as before). `Scene.hairmesh.weld_ends` and
    `attach_ends` stay registered (unread), the weld pie and `hairmesh.weld` stay registered, and the Draw's scripted
    `ends_json` still welds or attaches the ends it names.
  - Left alone, because they share anchors on purpose: Zip, crowns and their connectors, X-junctions, Create Curve
    Between the Anchors (welded to both), a Lock drawn from selected anchors, Merge Anchors at Identical Places,
    Segments to Curves and Average (ends the curves share stay shared), Apply Symmetry, Unweld, Split, Extrude.
  - From code: `ops_gizmo.weld_by_hand()` and `attach_by_hand()` say False; nothing of `hs` or `S` changed.
  - Tested in background Blender (`tests/by_hand.py`): the switches, the release that asks no weld pie and attaches
    nothing, the Draw's ends and its hover, an end attached before still sliding along its curve, the Viewport tab
    without the two checkboxes. **Not tried by hand in a window.** To check it by hand: drag an anchor onto another
    one and let go (no pie, no magenta anchor); drag a curve's end over another curve (no green dot, nothing
    attaches); draw a curve starting on another curve's anchor, with Anchors and with Freehand (its own new anchor,
    not welded); open an older file with an attached end and drag it a little along its curve (it slides).
- **One project (1.2.129):** the Hair tab's **Project** dropdown is the Hair Shapes project (a file with a
  HairShapes collection and no project lists "HairShapes (lock sections)"). New Project (either tab) and Set
  Head fill the add-on's `hs_shapes` (the project's collection, "Hair Shapes: <name>") and `hs_surface` (its
  head), and a mesh set in the Hair tab's Head becomes the project's head. Braid along Curve, Bun and Cards to
  Hair put their sections under the project's collection. Tested in background (`tests/project.py`): the
  Hair Shapes Outliner lists only its own groups, its collection tree (`sync_collections`) leaves a braid's
  collection and objects where they are, and after a save and reload the braid is still under the project
  and its hair still grows. The panels were not tried by hand in a window.
- **Grow Hair (1.2.147):** one button for both kinds of section, in the Hair tab's 4 Grow Hair panel where
  Convert Section and Strands from Hair Shapes were (both stay registered, `hair_shapes.convert` and
  `hair_shapes.shape_strands`, with the same output; only the panel no longer shows them).
  - Its menu lists **All sections**, then every section of the project, the drawn ones marked "(drawn)".
  - A drawn section (a Hair Shapes group): its meshes are built first (Build Meshes and Confirm, on that group
    alone) when it has none yet, when walls were added that no mesh covers, or when a mesh's walls changed since it
    was built (the test the Build Meshes tab uses, `meshes.changed`). Then strands grow as Strands from Hair Shapes
    grew them. A sub-group built as a mesh of its own keeps its own mesh. A mesh with no record of what it was built
    from counts as changed: after a file is opened (the record lasts one session) the first Grow Hair builds the
    section again, and a crown's mesh always. A Build Meshes preview (orange) waiting for Confirm stops it, saying so.
  - A lock section (tube locks, strips, cards, a bun shape, a braid): its hair grows straight away, as Convert
    Section grew it. A bun with a Rope or Braid covering and a scalp braid grow from what is drawn on them, through
    their own Grow Hair (`hair_shapes.cover_hair`, Braided Bun's settings; tested on a Rope-covered bun), drawing it
    again first when the shape changed; a live hanging braid grows through it too, with the braid buttons' settings
    (1.2.149).
  - One section: its hair (`Hair <section>`, `Strays <section>`) is made again with the settings. All sections:
    the sections without hair get it; the others keep theirs, and drawn ones whose walls changed are built again
    (their hair follows).
  - The settings are one set (the redo panel): the Look, Children, guides, Layers, Clumps, ends and strands. The
    ones the two old buttons set differently keep each kind's own value: **Children: By kind** (Layers on drawn
    sections and on lock sections with a mesh, Clumps on curve locks), **Smoothness: By kind** (drawn 0, lock 2) and
    **Clumping: By kind** (drawn 0.7, lock 0.55). Untick By kind to set one yourself; a Look sets Clumping itself
    and Children to Layers. Strays stay as each old button made them.
  - The hair goes into the project's **Hair** collection (a child of "Hair Shapes: <name>", tagged
    `hs_hair_collection`; Stack, Tubes, Hide and Delete Section never list it). Without a project (a lone
    HairShapes) it stays at the top of the scene. `hs.hair()`, `S.strands()` and the old buttons still put new
    hair at the top of the scene.
  - So that the hair shows in Solid view, the meshes and mesh shapes it grew from are drawn as wireframes
    (Object > Viewport Display > Display As puts one back). Before, a converted mesh drawn solid hid the strands
    inside it at Viewport 0.1.
  - Python: `bpy.ops.hair_shapes.grow_hair(section="Bangs", ...)` (`section="__ALL__"` for all);
    `grow.build_plan(root, P, group_id)` says what it would build and why; `grow.hair_collection(project)`.
  - Since 1.2.170 it builds and confirms the meshes in one pass, so the rest of the hair is evaluated again once per
    grow, not three times (see "Growing section after section" in Gotchas).
  - Tested in background (`tests/grow.py`, a made-up ball head): on a drawn group, on curve locks and on a bun the
    modifier stack (every input) and `strand_counts` equal the old buttons' with the same settings; a group never
    built, one with a new wall and one with a moved curve are built first, one without edits is not; a live
    hanging braid and a bun grow through it; All keeps the hair it finds; the hair is in the Hair collection. `tests/panels.py` now expects Grow Hair in the
    Hair tab where it expected Strands from Hair Shapes and Convert Section's menu (the two it replaces). A
    scripted move of one group's points (a whole-project redraw) also marked an untouched group as changed, so All
    built it again (the same mesh, some time lost); the Build Meshes tab counts it changed too. **Not tried by
    hand in a window.** To check by hand: New Project, draw three curves, F, then 4 Grow Hair > Grow Hair >
    Group 1 (drawn): the mesh is built, the hair grows and shows, the mesh is a wireframe. Move a curve's point,
    Grow Hair again (the info bar says "meshes built"); open the redo panel and change Look, Children and By kind.
    Add Bun, Grow Hair on it; All sections; look at the Hair collection in the Outliner.
- **Gather into Project (1.2.148):** a file made before one project (1.2.129) has its HairShapes collection at the
  top of the scene and its hair loose in the Scene Collection; Strands from Hair Shapes, Convert Section and the
  Braid, Bun and Cards buttons still put new hair there. The Hair tab's 1 Setup panel then says what is outside, e.g.
  "Outside this project: HairShapes (3 sections), 5 hair objects", with **Gather into Project**. Nothing moves when
  a file opens; only the click does it, as one undo step.
  - HairShapes moves under the project's collection whole, with its sections inside it (where `hs.lock` and the
    others make it in a file with a project since 1.2.129), its eyes in the Outliner as they were. Every
    `collection="HairShapes"` call finds it by name as before. In the section lists it is one lock section.
  - The hair objects that grow from it, from a section in it, from one of the project's drawn groups, or that are
    a bake of such hair, move into the project's Hair collection (as Grow Hair's). Only collections and links
    change: the hair reads its section by pointer and a bake finds its source by name.
  - Python: `gather.outside(context)` (what is outside: the project's collection, HairShapes or None, the hair
    objects), `gather.gather(context)`; `bpy.ops.hair_shapes.gather()`.
  - Tested in background (`tests/gather.py`, a made-up ball head): HairShapes at the top with a coded lock and a
    section (its eye off), its hair, strays and a bake, then a project with a drawn group's hair; the notice reads
    "HairShapes (1 section), 5 hair objects"; after the gather `report()` and every hair object's strands are
    the same, again after a save and reload, and the bake still unbakes to its source; one undo puts the file
    back (the test pushes the undo step a click pushes: an operator called from a script pushes none). **Not tried
    by hand in a window.** To check by hand: open a file made before 1.2.129 (or make HairShapes with `hs.lock`
    before New Project), look at 1 Setup, click Gather into Project, look at the Outliner, Ctrl+Z.
- **Panel order (1.2.131):** the Hair tab runs Project (Project, Head, Hair cap, Material, Viewport),
  Reference Views, Sections and Hair (Hair Shapes, Braids, Shapes, Convert, Bake, Use), then Hair
  Settings and Hair Material for the selected hair. The Hair Shapes tab runs Project, Outliner,
  Selection, Build Meshes (was Conversion), Viewport, Shortcuts. Only labels and order changed: every
  operator id is the same.
- **One Hair tab in stage order (1.2.146):** the sidebar's Hair and Hair Shapes tabs are one **Hair** tab. Its
  panels run in the order of the work, each titled with its stage (later panels of a stage after a colon):
  | Panel | Holds | Was |
  |---|---|---|
  | 1 Setup | Open Hair Studio, Project + New, Head, Hair cap (+, Fit), Material, Viewport; sub-panel **Hair Shapes File** (closed): name, counts, the .hairmesh file, Set Head, Save, Export, Import, New, Migrate | Hair > Project; Hair Shapes > Project's file rows |
  | 2 References | Load Reference Views, the views, opacity, lens, frame; Draw on Reference and Fit Reference | Hair > Reference Views; Sections and Hair's Hair Shapes box |
  | 3 Draw | The Hair Shapes tool switch, its sub-tools, the D pop-up | Hair Shapes > Project |
  | 3 Draw: Outliner, Selection (Anchors, Curve, Wall, Group, Scissors), Viewport | as before | Hair Shapes tab |
  | 3 Draw: Braids, Buns, Cards | Add Bun, Live Braid, Scalp Braid (on your curve), Scalp Braid around a Point, Braid along Curve, Braided Bun, Make Editable, Cards to Hair, Flip Roots; sub-panels Bun Shape, Braid, Scalp Braid | Sections and Hair |
  | 4 Grow Hair | Grow Hair (since 1.2.147; Strands from Hair Shapes and Convert Section before) | Sections and Hair |
  | 4 Grow: Build Meshes | as before (closed) | Hair Shapes > Build Meshes |
  | 5 Style | Tubes On / Off, Hide, Stack Sections, Delete Section | Sections and Hair's Shapes box |
  | 5 Style: Hair Settings, Hair Material | as before | Hair tab |
  | 6 Check | as in 1.2.140 | Check |
  | 7 Bake & Export | Bake Guides, Bake Strands, Unbake, Follow Head, Export Groom | Sections and Hair's Bake and Use boxes |
  | Hair Shapes Shortcuts | as before (closed) | Hair Shapes > Shortcuts |
  - Every panel keeps its id (`HS_PT_project`, `HS_PT_panel`, `HAIRMESH_PT_selection`...; sub-panels keep their
    parents), and every operator id is the same. **Hair Shapes Is Hidden Here** (Filter Add-ons) still shows,
    first in the Hair tab. The Hair Shapes panels still measure the sidebar for their rows.
  - Blender keeps each panel's open or closed state itself, and Python can't open a panel. So a later stage
    doesn't open by itself: until it has something to work on it shows one line saying what comes first (4 Grow
    and 5 Style: "No section yet (3 Draw)"; 6 Check: nothing drawn or grown; 7: "No hair yet (4 Grow Hair)").
  - Add-on preference **Hair panels outside Hair Studio** (on by default): off, the Hair tab shows only in the
    Hair Studio workspace (right-click a workspace tab > Open Hair Studio gets there). From Python: the add-on's
    preferences' `hair_panels_outside`; `studio.panels_here(context)`.
  - The status bar and report lines that named old panels now name the new ones ("Set the Head first (1 Setup
    in the Hair tab)", Add Bun's "3 Draw: Braids, Buns, Cards > Bun Shape").
  - Tested in background (`tests/panels.py`): the order above; no panel left in a Hair Shapes tab; every
    operator, menu and pop-over the two tabs offered in 1.2.145 (69, recorded with a project, a drawn and a
    coded section, hair, the hair selected) is offered by a panel of the Hair tab, drawn into a stand-in layout;
    on an empty scene the later stages show their line instead of their buttons; the notice's poll; the
    preference off hides every panel outside the studio and shows them in it; the rows' width measure.
    `tests/project.py`'s panel order now expects the one tab. In a windowed Blender started by a script, with
    screenshots: the studio with the Hair tab, stages 1 to 7 in order, the reference view's header. **Not tried by
    hand.** To check it: in Layout and in Hair Studio, read the Hair tab top to bottom; draw a lock and see 4 Grow
    Hair and 5 Style fill in; Edit > Preferences > Add-ons > Hair from Shapes > untick Hair panels outside Hair
    Studio: the Hair tab goes from Layout and stays in Hair Studio; in a workspace with Filter Add-ons on and Hair
    from Shapes unticked, switch the Hair Shapes tool on: the notice shows.
- **Hair Studio (1.2.138):** a workspace (a tab along the top of the window, like Layout or UV Editing) laid out
  for hair. **Open Hair Studio** at the top of the Hair tab's Project panel, or in the right-click menu of the
  workspace tabs, adds it to the open file the first time and switches to it after that (no second copy). It
  brings no objects, and it is saved with the file like any other workspace. Blender's own + menu of new
  workspaces can't take an add-on's entry.
  - The screen: the main 3D view (the Hair Shapes tool on, Solid shading, the sidebar open), a narrow **reference
    view** right of it (a 3D view that looks through a camera of its own: a local camera), Blender's Outliner and
    Properties on the right. The status bar is the window's. Filter Add-ons stays off, so other add-ons show there
    too. The workspace carries the custom property `hs_studio`, by which the add-on knows it.
  - It ships as `scripts/hair_studio.blend` (158 KB), appended with `bpy.ops.workspace.append_activate`. Blender
    can't make a workspace from Python, and splitting an editor needs a window, so `scripts/hair_studio_build.py`
    rebuilds the template in a windowed Blender (the command is at its top). It was saved with Blender 5.3.1.
  - Blender drops a workspace's tools and its sidebar tab when it is appended. So the add-on switches the Hair
    Shapes tool on once the window shows the studio, and since 1.2.165 puts the sidebar on the **Hair** tab (see A
    tidy new studio below; before, it opened on Item and you clicked Hair once).
  - From Python: `from <add-on package> import studio; studio.open_studio(bpy.context)` returns (workspace,
    appended); `studio.find()` is the studio in this file or None; `studio.is_studio(context)`.
  - Tested in background (`tests/studio.py`): appended once with 4 editors (2 3D views, Outliner, Properties), the
    reference view on its local camera, Solid shading, the tag, no objects added, a second click adds no copy, and
    the studio is still there after save and reload. In a windowed Blender started by a script: the window
    switches to the studio, the Hair Shapes tool comes on, a second click from Layout switches back with no copy;
    the sidebar opened on Item (see above). **Not tried by hand.** To check it: in Layout, Hair tab > Open Hair
    Studio; check the tool and the four editors, drag the borders between them, click Hair in the sidebar if it is
    not open. Right-click a workspace tab > Open Hair Studio from Layout. Save, reopen, click Open Hair Studio
    again: still one Hair Studio tab.
- **The reference view (1.2.139):** Hair Studio's narrow 3D view looks through the reference cameras as a camera of
  its own (a local camera), with the picture over it. Its header has **Front**, **45**, **Side** and **Back**: the
  views loaded at those angles (45 and Side: her left, else her right; the one shown is pressed). With none loaded
  it says "No reference views" with **Load Reference Views**; once they load, it shows the Front one. In Hair
  Studio the Reference Views panel's buttons aim the reference view too ("Aims the reference view"), so the main
  view stays free to orbit. Elsewhere they aim the view they are clicked in, as before.
  - From Python: `bpy.ops.hair_shapes.ref_look(camera="Ref Front", reference_view=True)` aims the studio's
    reference view (without the studio: this view); `ref_views.look_through(area, camera)` does it to any 3D view;
    `ref_views.studio_buttons(scene)` lists the header's (label, camera).
  - Tested in background (`tests/reference.py`, test_reference_view): the header's buttons of the views loaded,
    Look Through in the reference view and from the main view with reference_view, each leaving the main view
    (its own camera off, its perspective and place) and the scene's camera alone; without reference_view the
    main view looks through it, as before. In a windowed Blender started by a script: the header drew with and
    without views loaded, with no error, and the sidebar's button aimed the reference view. **Not tried by hand.**
    To check it: in Hair Studio, Load Reference Views (the reference view shows Front), click 45, Side, Back in
    its header, orbit the main view meanwhile; click a camera in the sidebar's Reference Views panel.
  - **Views loaded before the studio** (1.2.162): Load Reference Views in Layout, then Open Hair Studio for the first
    time, and the new reference view starts on the scene's Front (else its first view), fitted once the window shows
    it. Before, it opened on no camera. Only that view changes: no other view, nor the scene's camera or selection.
    No reference cameras in the scene: it stays empty. A studio already in the file keeps the view it was left on.
    Tested in `tests/studio.py` (test_reference_loaded_before), and in a windowed Blender started by a script.
- **A tidy new studio** (1.2.165). Open Hair Studio, the first time in a file, now sets the new studio's two 3D views
  up for the work. Nothing else changes: no other workspace or 3D view, no view's angle, place or lens, no camera
  or its picture, and not the selection or the scene. A studio already in the file is switched to as it is, with the
  person's own settings (a later click changes nothing in it).
  - **The reference view** keeps its overlays on, since the camera's picture is one of them. It also keeps its
    shading and the selected objects' outline, so the hair still lies over the picture to compare. It leaves out what
    Blender drew over the picture: the floor grid and its axes, the 3D cursor, relationship lines, object origins,
    Extras (lights, cameras, empties), the view's name in the corner and the navigation buttons. Their camera button
    took the view out of the picture. `studio.REFERENCE_OVERLAY` and `studio.REFERENCE_SPACE` list them. Hiding the
    camera object type (Viewport: Object Types) is never done: it hides the picture too. In a window, a screenshot
    of the reference view showed the red test picture over 13.6 % of it with these off and 13.5 % with every
    overlay on. With cameras hidden as a type it showed 0.2 %.
  - **The main view** leaves out relationship lines only (`studio.MAIN_OVERLAY`). Its grid and its 3D cursor stay:
    Scalp Braid around a Point and the bun buttons place things at the cursor.
  - **The sidebar opens on the Hair tab.** Blender lists a sidebar's tabs only once it has drawn it, and only then
    takes `Region.active_panel_category`. Before that, and in background mode, the setting is read-only. So the
    studio's timer sets it once the window has drawn the sidebar, tries again for up to 3 s, and says in the console
    if it could not. A closed sidebar is left closed. The sidebar still takes its width of the main view on a small
    screen: N hides it, and the add-on has no supported way to make it narrower.
  - From Python: `studio.tidy_views(main, ref)` (returns what it turned off), `studio.sidebar_tab(area)` (True once
    on Hair or nothing to do, False until Blender has drawn the sidebar).
  - Tested in background (`tests/studio.py`, test_tidy_views): each setting on a new studio, with and without
    reference views loaded before it; every other screen's 3D views, the selection, the reference camera and its
    picture (image, opacity, depth, place, lens) unchanged; the person's changes in the studio (grid back on in
    the reference view, cursor off and sidebar closed in the main view, Texture colour) kept by a second Open Hair
    Studio and by a save and reload; `sidebar_tab` on a stand-in sidebar before and after it is drawn, without a
    Hair tab, and closed. In a windowed Blender on the factory scene (`tests/studio_window.py`, its own window, no
    input): the sidebar comes to Hair and the tool on, the picture shows, Layout's view, the selection and the
    scene's camera are as they were, and a second click from Layout changes nothing. **Not tried by hand.** To
    check it: in a new file, Load Reference Views, then Open Hair Studio. The reference view should show the
    picture with no grid, cursor or corner text over it, and the sidebar should be on Hair.
  - Not changed: the banner the Hair Shapes tool draws at the top of every 3D view about built meshes. It still
    shows in the reference view.
- **Check panel (1.2.140):** buttons on checks the Python API already has, in the Hair tab after Sections and Hair.
  Their results open in a pop-up under the mouse; the first line also shows in the status bar.
  - **Hair Inside Head?** is `hs.report(hair, surface=Head, shapes=the project's collection, cap=Hair cap)`:
    strands that go into the head (and how deep), roots more than 1 mm off the cap, strands that run backwards
    along their own lock, and the objects whose direction is untested (baby hair, or no lock along them: 1.2.175).
  - **Bare Scalp** is `hs.coverage(Hair cap or Head, hair=hair)`: the share of the scalp no hair covers and each
    bare patch over 1 cm2 and where it is. It shows the cap (if hidden) with the bare scalp in red, and turns the
    3D views of the screen that are in Solid to Color: Attribute. **Clear Bare Scalp** (the X beside it) removes
    the `hs_bare` attribute and puts the views' colour and the cap's visibility back. Before any hair, it measures
    the sections (the blockout).
  - Both check the selected hair, else every hair object in the scene, and read the hair as the viewport shows
    it, at the Project panel's Viewport share (their tooltips say so). They need the Head (and Bare Scalp the Hair
    cap or the Head) set in the Project panel, and say so if not.
  - **Check Through Head** (the Hair Shapes curves and walls, unchanged), **Count Strands** (its per-object table
    now also in a pop-up; the status bar line is the same) and **Game Budget** (`hs.game_budget`, unchanged) moved
    here from the Use box of Sections and Hair, which now says where they are.
  - From Python: `from <add-on package> import check`; `check.LAST` holds the last numbers each button showed
    ("inside", "bare", "counts", "budget"); `check.inside(context)`, `check.bare(context)`,
    `check.clear_bare(context)`.
  - Tested in background (`tests/check.py`, a ball head, a cap and two locks, one diving into the head): each
    button gives the same numbers as the call (report, coverage, strand_counts; Game Budget's result is where a
    second call starts), Bare Scalp shows the hidden cap with the attribute and Clear Bare Scalp hides it again
    and removes it. `tests/project.py`'s panel order now lists Check. In a windowed Blender started by a script:
    the four buttons ran and opened their pop-ups with no error; the view went to Attribute and back to
    Material. **Not tried by hand.** To check it: grow hair, open the Check panel, click Hair Inside Head?, read
    the pop-up; click Bare Scalp (red on the cap where no hair is), then the X; select one hair object and click
    Count Strands.
  - **No green on no strands, and This project only** (1.2.161). Hair Inside Head? said "No hair inside the head"
    (green) when no strand was read at all, e.g. a scene of empty hair objects left by an old project. Its first
    line is now green only when every checked object gave strands and none goes into the head, is off the cap or
    runs backwards; else it is red and says how many objects gave none ("Nothing checked: ..." when none did) and
    names the empty and the unread ones (the first three, then "and N more"). **This project only** (under the
    Check buttons, `Scene.hs_check_project`, off by default) checks, with no hair selected, only the hair of the
    project picked in 1 Setup: hair in its collection, shown or hidden, and hair elsewhere that grows from its
    sections (Gather into Project's rule), not the empties of other projects; hair Gather into Project would bring in
    is named as not checked. Selected hair still comes first; with no project picked it refuses rather than check
    the whole scene. Bare Scalp's operator has **Measure only** (`measure_only=True`, `hs.coverage(name=None)`): no
    attribute, the cap's visibility and the views as they were (a hidden cap is enabled only while it is read, as
    `hs.coverage` does). Python as before: `check.hair_to_check(context, project=None)`,
    `check.inside_lines(result, outside=())`, `check.bare(context, write=True)`, `check.LAST["scope"]`
    ("selected", "project" or "scene"), `check.project_hair(scene)`.
    - Tested in background Blender (`tests/check.py`): made-up report dicts (empty, unread, off-cap, backwards, 30
      empties); a scene of 24 empty hair objects (half hidden) and one whose section is gone gives red, alone and
      beside real hair; This project only checks the project's hidden hair and its loose strays (the same numbers
      as `hs.report`/`hs.coverage` on them), names an older HairShapes' hair as outside, measures the blockout
      before any hair, and refuses with no project; Measure only on a hidden, disabled cap leaves selection,
      visibility and colour attributes as they were. **Not tried by hand in a window.** To check it: in a file
      with old empty hair objects, click Hair Inside Head? (red), tick This project only and click again.
- **The head, not the cap (1.2.141):** when the add-on guesses the head, it is never a hair cap, a mesh
  the add-on made, or hair, and a mesh parented to a mesh it lies on (a cap on its head) gives way to that
  parent. This covers New Project's dialog (its **Head** field is now filled from the active object by
  that rule, and can be changed there; a note says when the active mesh was a cap and the head under it
  was proposed instead), the Reference Views' head when the Hair tab's Head is empty, and the Hair tab's
  **Head** field: its list and eyedropper leave out hair caps (`hs_cap_of`, or any scene's Hair cap),
  Hair Shapes curves and built meshes, collision proxies (tagged `hs_made` from 1.2.141, or named
  "... Collision Proxy" before), fitted references and the scene's Reference. "Lies on": at least 80 % of
  its vertices are within 5 % of its own size of the parent's surface (as stored, no modifiers).
  - From Python nothing changes: `bpy.ops.hairmesh.new_project()` without `head=` takes the active
    mesh as before, and `S.project(head)` the head given. `head="Name"` picks the head by name.
  - Tested in background (`tests/head_pick.py`): a ball head moved off the world's middle, a cap of
    one's own (no tag) over its top parented to it and active, a hat parented to the head but 40 cm
    above it, a cap the add-on would tag, a proxy, a fitted reference, a built mesh and a hair object.
    **Not tried by hand in a window.** To check it by hand: parent a cap mesh to the head, click the
    cap in the viewport, then Hair > + beside Project: the dialog's Head should name the head, with a
    note about the cap. Click the Head field's eyedropper and click the cap: it should not take it
    (Blender keeps the field as it was); click the head: it should.
- Turn off **Attach Head to Project** in New Project, or use `S.project(head, name, attach_head=False)`,
  to read a head without changing its tags or parent. Keep the project root and the head together
  yourself when moving or appending such a project.
- `pts = S.reference_path(mesh, rays, depth=0.002, rise=0.004, max_height=0.018)` traces a Freehand
  stroke on the full reference mesh with Keep All. Give it a list of (origin, direction) pairs in
  world space, root first, then use `S.curve(group, pts)`. Depth, rise, deeper and max_height are
  distances in metres. Change the viewing direction along the stroke to trace round the skull.
  A missed ray raises an error with its index, so a hidden turn never silently disappears.
  Since 1.2.114 a stroke that `rise` would take through the head (rooted behind an ear, with
  `cap=`) gets a longer rise; `report=[]` says what was done. See Measure from Cap above.
  With `cap=cap, root_on_cap=True` (1.2.163) Depth and Max Height come from the head, the root goes on
  the cap, and the length stays `off_skin` off the skin: Root On Cap, Length Off Head, above.
  With `lead_in=0.003` and no `rise` (1.2.171) the trace keeps its height to the part, and the root goes on the
  surface under the first point with a 3 mm bend up into it: Lead In, above.
  Tracing strokes in turn on the full reference and on a tie or ring keeps both trees (1.2.176). Before that, each
  switch rebuilt the full reference's tree. `S.reference_trees()` lists what is kept, `S.forget_references()` frees
  it: Reference trees kept, under Gotchas.
- **The root** of each lock is its walls' first row: every curve's first point (a lock rooted on a
  crown's connector roots there). Draw every curve root first; the mesh's `hs_roots` says how many
  root edges it got (segs × walls, twice with symmetry). 0 means no strands from it.
- **Live:** each group's strands read its section `Strands <group>` (a collection outside the scene,
  kept filled by the tool as it converts). Edit curves or walls, Convert and Confirm again, and the
  strands follow. The converted meshes can stay hidden (Live view): the strands still read them.
  All the curves joined by walls are one lock and rebuild together, about 15 ms per curve. On a sheet that
  would take over 0.3 s (some 20 curves or more) every edit lands at once: a drag moves the curves with the
  cursor, and the walls catch up once the editing pauses for 0.6 s. Convert always builds from fresh tables.
  Hide the hair while editing, or it regrows with the walls.
  Hiding a group's collection in the Outliner hides that group from the tool too: its curves, anchors and walls
  are neither drawn nor clickable until the collection shows again.
  Deleting a group (Delete Group, X in the Outliner) takes its section and strands along with its
  meshes (before 1.2.30 they stayed behind, empty), so a group drawn again under the same name gets
  the same names for its hair. From code: `S.delete(["Back", "Side"])` (1.2.92), outside `S.batch()`.
  Each group has a collection of its own name under the project's, holding its live walls and its
  converted mesh. Before 1.2.93 a group made from code left both loose in the project's collection,
  beside an empty collection for the group once a panel operator ran. They now land in the group's
  collection, and ones left loose by an older version move in at the next change to the project.
  A group collection that already holds objects is left as it is.
- Its project lives in the .blend (a text block) and saves as `.hairmesh` (File > Export), the
  format HairMesh and the original app read. The separate HairMesh add-on must be off: with it on,
  Hair Shapes stays off (their operators share names), and the sidebar says so.

Rules that make it look like hair:
- **Fill the volume:** the tubes together are the hair's whole volume as the reference shows it.
  Overlap neighbours by about 30% of their width, so no scalp and no gaps show between them.
  - Each tube grows strands only around itself, so every V-groove between two round tubes becomes
    a gap in the hair. Tubes side by side in one sheet, like bangs or a curtain, get flat, wide
    cross-sections that overlap with no groove at all.
  - Before going on, convert such a sheet on its own as a test, and look at it straight on and from
    below for gaps.
- **Smooth shapes:** each shape is a smooth, round-ended chunk. Flat slabs, torn or jagged edges,
  and plates with scalp between them don't become hair.
- **Vary them:** widths, lengths and slight angles all differ, as no two shapes are alike. Even
  spacing reads as a helmet.
- **Parting:** the roots on both sides sit 1–3 mm apart along it, each side's locks leaving it in
  opposite directions. Near the part, keep the hair flat on the scalp: lift each lock only its
  radius, and let it rise for volume a few centimetres away. Locks that stand up at the part make
  two ridges with a dark groove between them, and the part reads as a black seam, not a thin line
  of scalp. A creased `strip` per side, rooted along the part line, gives the cleanest line.
  Hair traced off a high sculpt at a part: place it with Lead In (`lead_in=0.003`, no `rise`), not Root Rise.
  Root Rise draws each side's trace down over the first few millimetres and leaves that groove.
- **Gathered locks** (into a tie or a braid) all end at the tie point. Put a tie there.

When the blockout is built, layer it:
```python
hs.stack(["Nape", "Around ears", "Back", "Sides", "Crown", "Bangs"], head)   # nearest the scalp first
```
- Wherever a lock of a later section passes over an earlier one, `stack` lifts it along the scalp's
  normal until it clears the earlier one. Roots stay put, and the lift is smoothed along the lock.
- Leave braids and tails out of the list; they hang free.
- Run it again whenever you change a section.
- `keep=[...]` (1.2.130): sections in the list that are never moved, and that the later ones are lifted over,
  point by point. The Hair tab's Stack Sections keeps the drawn sections (Hair Shapes groups) this way: the
  project builds their walls and meshes from its curves, so a lift there would be undone at the next change.
  Tested on a tube lock lying in a group's walls: the lock rose 5 mm, the group's meshes and the project's
  saved text stayed the same. Tubes and Hide act on the lock sections only (Hide on the project's collection
  would hide the tool's curves too: turn a group's eye off in the Hair Shapes Outliner).

## 5. Check the blockout before any strands
**Judge the hair, not the tubes.** Coloured tubes can't tell you what the hair will look like. A
groove between two tubes, a ring of scalp, or a crown in two halves all look fine as tubes, and
only show once they're strands. So after every change to the blockout, look at it as hair:
```python
r = hs.look(["CamFront", "CamLeft", "CamBack", "CamTopBack"], "look", cap=cap, head=head, children=30)
```
- `look` converts the blockout to strands for a moment, renders them from each reference camera
  beside its picture (`look/look_<camera>.png`), measures bare scalp with `coverage`, then removes
  the strands again.
- Look at every picture closely, against the reference: gaps, grooves, the parting, how sections
  meet, the silhouette. Fix the tubes, then look again.
- `hs.coverage(cap)` alone measures the tubes: how much of the scalp no hair covers, each bare patch
  over 1 cm² and where it is on the head. It colours the cap red where bare (to see it, render the
  cap for that picture only, with Workbench's Attribute colour). Inside the hairline, no scalp may
  show: get it to no patches. Then check the strands the same way, and in renders with the cap hidden.
  `hs.coverage(cap, hair, name=None)` (1.2.119) measures without writing the colour attribute and
  without changing the cap's active colour. The cap and the hair can stay hidden or disabled: see
  "Hidden hair, cap or head" under `hs.report` in section 7.

Then check it in detail:
1. Turn the tubes on with `hs.preview("HairShapes", on=True, material=grey)`.
2. Check the layers: `hs.sections(cam, ["Nape", ..., "Bangs"], "sections_left.png")` draws each
   section in its own colour, beside the reference.
   - It prints each section's share of the visible hair.
   - Where the reference shows the crown's hair sweeping over the ears, the crown's colour should be
     the one there.
   - Where the bangs meet the sides, the bangs' colour should lie over the sides' edge, with no
     skin between them unless the reference shows it.
   Repeat after converting, with the hair objects: `{"Crown": [hair, strays], ...}`.
3. Measure every view: `hs.compare(cam, "HairShapes", "cmp_front.png")`. It prints, in millimetres
   and as positions you can move points to:
   - how much of the reference's hair is missing and how much yours adds, in each part of it;
   - the outer edge every 1 cm of height (+ is yours further out);
   - the bang line and hairline (+ is yours lower);
   - and writes the reference, yours, and a picture of the differences (red missing, blue extra).
4. Fix the blockout until, in every view, the outer edges are within about 5 mm at most heights,
   the bang line within 3 mm at the median, and no part has more than about 10% missing or extra.
   Fix the silhouette, the bang line, the part, the gather points and the braid length here.
   Strands never fix a wrong blockout.
5. **Check every row of your reading table** against the sections picture and the reference, in each
   view that shows it.
   - Write a verdict per row: where its roots are, its path, its end, and which side of each obstacle
     it passes. Each one matches or it doesn't, with what you saw.
   - Fix every "doesn't" and look again. Numbers that pass don't excuse a section that starts in
     the wrong place or goes the wrong side of a horn.
   - Put the table and the verdicts in your report.
6. Also render every view from its camera, side by side with the reference. Keep these renders. The
   person reviews them, and they are the "before" in your report.

## 6. Convert
`HairShapes` may sit under the Hair Shapes project's collection (1.2.129): `hs.lock`, `hs.strip`, `hs.bun`,
`hs.braid` and `cards_to_sections` make it there when the scene has a project, at the top of the scene
otherwise, and one that exists stays where it is. Every `collection="HairShapes"` (the default) looks it up
by name, wherever it sits.
```python
hs.to_cap(cap, "HairShapes")                  # every lock rooted on the cap
hs.preview("HairShapes", on=False)            # tubes off (the hair ignores them, but they hide it)
bpy.data.collections["HairShapes"].hide_render = True
mat = hs.hair_material("M_Hair", colours=((0.0, rgb_a), (0.55, rgb_b)), by_streak=0.6, vary=0.1,  # strands
                       gradient=((0.0, root_rgb, 0.5), (0.4, root_rgb, 0.0)))                     # root 0 -> tip 1
main = hs.hair("Hair", material=mat, parent=head, cap=cap)
loose = hs.strays("Strays", material=mat, parent=head, cap=cap)
baby = hs.baby_hair("BabyHair", head, hairline, material=mat, cap=cap)
for ear in ears:                                        # a closed mesh round each ear, e.g. hs.convex_hull(
    for ob in (loose, baby):                            # "Ear Hull L", its vertices), hidden
        hs.clear_of(ob, ear)                            # deletes any strand within 4 mm of it or inside
print(hs.report([main, loose, baby], head, cap=cap))   # inside and off_cap must be 0
```
- **No hair in the ears:** strays and baby hair drift; Keep Out only keeps them out of the skin, so they still lie
  in the ear's bowl and run into the notch before the tragus. `clear_of` drops each strand that comes within 4 mm
  of an ear hull (hime, 2026-12-11). Build the hull from the head's vertices standing out past the skull by the
  ear; check it by eye in a close side view and a 45° view. Use it only on strays and baby hair: on a section that
  passes close above the ear or lies over it, it deletes the hair that belongs there.
- **How a lock becomes strands:** each lock gives `guides` strands round its edge, two inner rings
  of guides, and its centre line. Each guide then gets `children` copies around it, so a lock is
  a solid bundle.
- **Hand-made meshes:** any mesh in the collection with a creased root edge, or a UV seam along its
  root, converts too. It is smoothed (`smoothness`) and made denser (`density`) first; 0 and 0 (the
  default) keep it as modelled, one guide per root vertex. The sidebar's Convert uses 2 and 1.
- **Every detail stays a live modifier** on the hair object, so you can tune it there:
  Duplicate → Clump → Trim → (Thin Tips) → Frizz → Noise → (Curl) → Profile → (Tip Fade). `point_tips()` (1.2.183)
  adds Lock Tip Map right after Shapes to Hair and Lock Tips before Keep Out Of Head.
- **Children for big shapes:** `hair(..., layers=True)` (or a dict of `strand_layers()` settings) makes
  the children as copies of copies instead of Duplicate → Clump: 7 copies of every guide, each wandering
  off it on its own noise (`wander1`, 12 mm), then 10 of each of those wandering on their own
  (`wander2`, 4 mm), about one wave per `wave` (70 mm). Big clumps of finer strands, from noise
  alone. Use it on mesh shapes; on thin curve locks a centimetre of wander leaves the lock, so keep
  Duplicate → Clump there. The sidebar's Convert picks Layers by itself when a section has meshes.
  - Crimped or wavy: `wander1` 24 mm, `wander2` 7 mm. Tips that meet: `clumping` 0.5–1.
  - Strands: guides × layer1 × layer2. The roots keep `root_share` (30%) of the wander and reach full
    wander `root_fade` (30 mm) out, so the roots stay near the scalp.
  - The viewport shows `viewport` of the layer2 copies, but always at least one copy of each layer1 copy. So a
    low share can't show fewer than layer1 strands a guide. **Light Preview** (1.2.177, off by default) lifts that
    floor: `strand_layers(..., light=True)`, or `hs.light_preview(hair)` for hair already grown. See "Light Preview
    for Strand Layers" in the Gotchas.
  - **Clumps on dense guides:** a converted mesh (Hair Shapes, cards) gives guides 1–2 mm apart, so
    `clumping` (each copy back to its own guide) never shows: the hair reads as one clean, plastic
    sheet however strong it is. Use `hair(..., clumps={"size": 0.006, "factor": 0.7, "shape": 0.8})`
    (or `big_clumps(hair, size, factor, shape)` afterwards): uneven clumps of many strands about
    `size` across, each pulled towards its middle strand, taking in every layer of hair over a spot.
    `shape` says where they gather. At 0.8 (the default) they gather near the tips: a blunt fringe's
    hem breaks into points and stays whole above. At 0.3 they gather from high up: grooves all the way
    down, and on a fringe, see-through slits from the hem to the crown. Straight bangs and side locks
    6 mm × 0.7, shape 0.8. Hair combed back into buns 9 mm × 0.45, shape 0.8 (gathered only where the
    ends hide in the bun): at 0.3 the nape hair that rises to a bun, with nothing behind it, opened
    pinholes that read as sparkles under the ear, and at 0.5 sides seen at a grazing angle showed cords.
    A fringe at 0.65 with shape 0.3 reads as comb teeth. Frizz and noise come after the clumps and fill
    their gaps: keep frizz under about 1 mm and noise under about 1.5 mm on hanging hair, and about
    half that on hair combed tight to a bun, or its sheen breaks up into a dark fuzz.
- **Per-strand colour:** one colour on every strand reads as a smooth surface. Real and wig hair
  mixes strands: look at the reference up close (crop it, enlarge it 4x) before choosing colours.
  `hair_material` builds it in two layers, and the add-on's Hair Material panel edits both:
  - `colours=((0.0, black), (0.5, violet))`: each strand draws a random number 0-1 and takes the colour
    whose stretch it lands in (here half black, half violet). Strand by strand, the colours blend into
    one at a distance. `by_streak` is the share of strands that take their streak's colour instead: the
    strands made together (a Strand Layers first-layer copy and its copies, or a guide and its
    children, stored as `hs_streak`), a few millimetres wide. `by_clump` is the share that take their
    big clump's colour, over that: 1 makes whole clumps one colour, which reads as dyed stripes.
    `vary=0.1`: each strand up to 10% lighter or darker. `seed`: another draw.
  - `gradient=((0.0, rgb, cover), ...)` lies over the strand colours, 0 root to 1 tip. Cover (the stop's
    alpha) is how much it hides them: `((0.0, dark, 0.5), (0.5, dark, 0.0))` darkens the roots and
    keeps each strand's own colour below; cover 1 on every stop gives every strand that gradient.
    `gradient_length=0.04` lays it over the first 4 cm from the root instead of each whole strand, so
    a short fringe and a long lock change colour the same distance down (grown-out roots).
  - **Dyed ends in pieces:** `tip_share=0.55` lays the gradient over about that share of the big clumps
    (else streaks); the rest keep their strand colour root to tip. Look closely at a reference with
    coloured ends: often only some pieces of a lock are dyed and the rest stay dark into the tips. Drawn
    strand by strand, two colours blend into one muddy colour at a distance; whole clumps keep them
    apart, as the pictures show them. `stagger=0.1` moves each strand's gradient up or down by up to a
    tenth of the strand, so the colour changes along a ragged edge, not a line across the lock. The
    blue space buns' side locks: royal blue, pink (sRGB A665B5) covering from 0.65 and fading in from
    0.45, tip_share 0.55, stagger 0.1. A paler pink (B27CC2) rendered greyish white, not pink.
    Hair without big clumps has only streaks of 2 strands on a converted mesh: the pink then blends into
    pale lilac. `hs.big_clumps(ob, size=0.01, factor=0)` gives 1 cm groups for colour alone (a Clump Map,
    no Clump modifier, so no strand moves); hime side bangs, linear pink (0.30, 0.10, 0.32), tip_share 0.6.
  - The older `stops` (one colour, or a root-to-tip gradient) and `alt`/`alt_share` (a second colour
    for a share of the strands) still work and become the same two layers.
  - Direct colours on the hair BSDF come out much lighter than the number: dark brown is about
    (0.05, 0.022, 0.012) at the tip, (0.002, 0.0015, 0.0015) at the root.
- **Gloss:** `roughness` is along the strand: lower gives a narrower, brighter highlight. With
  `model="HUANG"`, `reflection` sets the white primary highlight; too much washes dark dye grey.
  Radial roughness and coat apply to the default Chiang model. A glossy wig fibre shows one crisp
  pale band across each lock; matte hair shows a broad soft sheen.
  - **A saturated dye (royal blue) that renders pale:** fix the gloss, not the strand colours. The
    blue space buns matched the pictures' deep blue with broad soft highlights at Huang, Reflection 0,
    Roughness 0.45, Transmission 0.75, Secondary 0.75. With Reflection on, AgX rolled the bright blue
    toward white: pale violet highlights on 11 % of the hair, against 1-2 % in the pictures.
    Transmission and Secondary 0.5 went too dark. Lighter strand colours, or strands shifted toward
    the highlights' hue, turned the whole hair teal or steel grey. The BSDF makes a dark blue absorb
    red far more than green, so light that passes through the strands comes out cyan.
- **Changing an existing hair's material:** Shapes to Hair sets the material inside the modifier
  stack, over the material slot, so a new slot material changes nothing. Use
  `hs.use_material(hair, mat)`, or the Hair Material panel's field and New.
- **Strays get their hair's material** (1.2.158). A section's hair and its strays ("Strays <group>") are two
  objects; strays left without a material render as bright white-grey specks over the hair. Now:
  - New Hair Material (+) and the panel's material field (Pick Hair Material, `hair_shapes.pick_material`, a search
    list) put the material on the hair and on its strays, also when only the hair is selected.
  - Strays picked on their own (the strays active, without their hair) get a material of their own and keep it
    when their hair's material changes or the hair grows again; picked together with their hair, they follow it
    again. The panel says which: "Its strays get it too", "Strays: they follow their hair", "Their own material".
  - Grow Hair, Convert Section and the Strands button, growing a section again (also from the redo panel with
    other settings), keep the material its hair had (and the strays' own), else new hair's material as before;
    strays added to kept hair get the hair's material. Before, a section grown again got the material for new hair
    (1 Setup), none when that was empty, and its old material was left with no users.
    Update Material and Make Controllable rebuild a material in place, so nothing to pass on there.
  - The 6 Check panel shows "N strays with no material" with **Give Strays Their Hair's Material**
    (`hair_shapes.strays_material`) when any hair has a material and its strays have none (an older file).
  - Python: `hs.strays_of(hair)`, `hs.hair_of(strays)`, `hs.is_strays(ob)` (a `hs_strays` tag from 1.2.158, else
    the name "Strays ..."), `hs.strays_follow(hair, mat=None)` (puts the hair's material on its strays, not on
    strays with their own), `hs.set_own_material(strays, mat)` (None: follow the hair again), `hs.own_material`,
    `hs.strays_bare(objs=None)` -> [(hair, strays)], `hs.kept_materials(obs)` / `hs.give_materials(obs, hair_mat,
    own)` around growing again. `hs.use_material` alone is unchanged: it sets one object.
  - Tested in background Blender (`tests/strays_material.py`, a ball head, a drawn group and a lock section): grown
    with no material for new hair, New Hair Material with only the hair selected gives both the same material (also
    on the evaluated strands); grown again, also with Children Clumps and another Spread, both keep it; strays' own material survives a pick and a regrow; the
    Check fix on strays with none and no tag. **Not tried by hand in a window**, nor rendered in Cycles. To check
    it: New Project, draw curves, 4 Grow Hair, select only "Hair Group 1", 5 Style > Hair Material > +, then click
    "Strays Group 1": it should show the same material; render in Cycles (no white-grey specks); Grow Hair again
    and look at both once more.
- **A hair material from before 1.2.13** (or made by hand around a Principled Hair BSDF):
  `hs.make_controllable(mat)` (the panel's Make Controllable) rebuilds it in place with the same
  colours and gloss, so every hair that has it keeps it, now with the panel's settings.
- **Colour:** for a colour change down a braid, choose gradient stops by where the change falls
  along that strand. A separate material per section is fine: put each section in its own shapes
  collection and call `hair()` once per collection.
- **Convert the bangs on their own** (their own collection, their own `hair()` call), so they get
  their own clump and trim. Bangs are what people look at first.
- **Ends:** when the strands of a lock all end at about the same length, full thickness, the lock
  reads as a solid block (clay), not hair, even with clumps and frizz. Three settings fix the ends.
  Convert Section, Cards to Hair and Strands from Hair Shapes show them as Trim, Thin tips, Thin bias,
  Clump lengths (not on cards: they have no big clumps) and Tip fade:
  - `trim` (m): each strand is shortened by a random 0 to `trim`.
  - `thin={"amount", "bias", "clump_amount"}` (or `thin_tips(hair, ...)` afterwards): each strand is cut
    by a random share of its length, up to `amount`. Most are cut only a little, and a higher `bias`
    keeps more of them near full length. With `clumps`, each clump is also cut by its own share, up to
    `clump_amount`, so the clumps end at different lengths.
  - `fade` (or `tip_fade(hair, fade)`): each strand eases to a point over that last share of its length,
    and stays full above it. `taper` thins the whole strand instead, so the whole lock gets thinner.
  - Measured on a hime wig (13 cm fringe, 32 cm side locks):
    - **Blunt, not machine-cut** (a hime fringe; the panel's defaults): thin 0.1, bias 1.8, clump 0.02,
      fade 0.15. The hem stays one straight line and its ends go soft.
    - **Natural ends** (hanging locks, a layered cut): 0.3, 1.3, 0.12, fade 0.2. Each lock ends in fading
      points, and low down a gap opens between its clumps, which reads as real hair.
    - **Wispy:** 0.45, 1.2, 0.2, fade 0.35. Thin, stringy ends. A fringe at 0.15, 1.6, 0.05 reads as a
      choppy cut, its clumps ending in steps.
  - Leave hair whose ends go into a bun or a braid without them: its ends don't show.
  - Softer ends make the hair look shorter. With the blunt settings, the solid hem of a 13 cm fringe
    rose about 8 mm. Make those shapes that much longer, so the solid part still ends on the measured
    line and the soft ends hang below it.
- **One sharp, curved tip per lock** (1.2.183): `hs.point_tips(hair)`, or 5 Style: Hair Settings > **Point Lock Tips**.
  For horns, plumes, flicked-out ends and side blades that should come to a needle but end like a brush, or whose
  inner edge has short clumps standing out like the teeth of a comb.
  - **Strand width is not lock width.** Tip Fade, the Profile's Taper and Root Taper make each strand thinner. Thin
    Tips and Trim make it shorter. The clumps gather strands to many small points, one every `size` (6 mm), and leave
    out strands that end far from the others. The layers' wander is as wide at the tip as anywhere, and frizz and
    noise come after the clumps and spread them again. So a lock whose guides meet in one point still ends about as wide
    as its wander, however thin its strands. More thinning only makes that brush see-through.
  - **The comb teeth** are guides that stop early. Where a trace ends on the side of a lock, the wall's columns next
    to it end there too, a row of them. The traces are right and stay as they are; only the strands go on.
  - **What it does.** It adds two modifiers and changes nothing else:
    - **Lock Tip Map**, on the guides. For each lock it finds the tip (where most of its long guides end) and the middle
      course of all the guides that end there. A guide that stops early on the side bends in over its last part and
      goes on along that course to the tip (**Carry On**). It keeps its root and its number of points.
    - **Lock Tips**, after the noise. Over the last **Tip Length** of the lock, every strand comes closer to the
      middle course at the same place along it, so the lock narrows along its own arc and is not straightened. Wander,
      clumps, frizz and noise narrow with it.
  - **Settings** (in Hair Settings, or as arguments; one left out keeps its value):

    | Hair Settings | `point_tips()` | Default | |
    |---|---|---|---|
    | Tip Length | `length` | 0.06 m | The part that narrows. A third to a half of the lock reads as a horn, a fifth as a cut lock with a soft point. At most three quarters of the lock is used |
    | Tip Width | `width` | 0.06 | The share of the lock's width left at the tip. 0.15 to 0.3 for a soft, fuller end |
    | Shape | `shape` | 0.5 | 0: full, coming to a point late. 1: long and thin |
    | Amount | `amount` | 1 | How much of it applies. 0: only Carry On is left |
    | Carry On | `carry` | 1 | How far the short strands go on to the tip. 0: they end where they ended |
    | Gather | `gather` | 0.03 m | Strands ending farther than this from the lock's middle keep their own ends |
    | One Tip | `one_tip` | off | All of this hair is one lock. Off: each connected piece of the shapes is one |
  - **Start** with the defaults, set Tip Length, then Tip Width. If the end is now too solid, use Thin Tips (0.1 to
    0.2) and Tip Fade: they work on the strands as before.
  - **Taking it off:** Remove Lock Tips, or `hs.remove_point_tips(hair)`. The hair is then point for point what it was.
    The two eye icons in Hair Settings switch each one off for a comparison; keep the viewport and render icons alike,
    or `strand_counts()` has to count on a stand-in.
  - **Limits:**
    - It is never added on its own, and Grow Hair has no setting for it. Growing a section again makes new hair
      without it: add it again.
    - The mesh, curves and walls do not change, so the shape in the viewport is still wider at its end than the hair.
    - A blunt end that should stay blunt (a fringe, a bob's hem) is not a lock with a tip: it would be pulled into
      one point. Use Thin Tips and Tip Fade there. For a sheet with several points, draw a piece per point, or lower
      Gather below the distance between the points.
    - Which lock a guide belongs to is read from the piece nearest its halfway point. Where locks drawn as curves
      run through each other, a guide can go to the neighbour's tip: grow them as separate sections, or use One Tip.
    - Two locks that touch and were merged into one mesh are one piece, with one tip.
    - Carry On changes where clumps form near the strands it lengthens, so some neighbours there move a little even
      before Tip Length. With `carry=0` every point before Tip Length stays exactly.
    - A coil that passes close to itself: a strand that stops early may join the wrong turn. Lower Gather.
    - The strands are closer together at the tip, so it looks denser and lighter or darker than before. The Profile
      tapers each strand along its new course.
    - It works on live hair (Shapes to Hair first). On plain baked strands it is refused; baking hair that has it keeps the result.
    - `strand_layers()` called again keeps Strand Layers right after Lock Tip Map: no need to call `point_tips()` again.
  - **Tested** in background Blender 5.3.1 on made-up hair only (`tests/point_tips.py`): a hook 16 cm long that turns
    100 degrees, read off the evaluated strands.
    - With layers, clumps, frizz, noise, Trim and Thin Tips (96 strands): 2 to 6 mm before the tip the lock is 15 % as
      wide as it was (0.24 mm against 1.64). Its middle stays within 0.2 mm of the hook. Points farther from the tip
      than Tip Length, roots, strand and point counts are exactly as before.
    - With `hair()`'s default modifiers and a head: the strands' ends lie 0.39 mm apart, against 6.47. Lock Tips sits
      right before Keep Out Of Head.
    - Trim and Thin Tips still cut the strands to different lengths. In the first case the ends are spread 2.49 mm,
      against 3.53, now mostly along the lock.
    - Two guides that stop half way reach the tip with no turn over 9 degrees, and stay on their own path near the root
      (first six points within 0.001 mm). Every other guide keeps every point. Carry On 0.5 goes half way.
    - Amount 0 with Carry On 0, and the hair after Remove Lock Tips, are the hair without it, point for point.
    - Two pieces keep two tips, One Tip makes one, a second tip outside Gather is left alone, and locks drawn as curves
      come to their own tips (within 0.1 mm).
    - Counting in place, `bake()`, the refusals, an older group in the file, the button and the Hair Settings rows.
  - **Not done:** not tried on a real groom or by hand in a window, and nothing was rendered. How a tip looks, and
    what the two modifiers cost on a dense section, is not known.

| Look | Knob (hair()) | Typical |
|---|---|---|
| Gaps between guides on a fat tube | `guides` (round its surface) ↑ | 16–32 for a 2–5 cm tube, so guides sit 5–10 mm apart |
| Too thin or see-through | `children` ↑, `strand_radius` ↑ | 40–100 per guide; 0.05–0.08 mm |
| Ends see-through, wispy bangs or lock ends | `taper` ↓ (the Profile's Shape; UI: Tip taper), `thin` and `fade` ↓ | taper 0.1 (default): full nearly to the tip; 0.5 thins evenly from the root, so a strand is a quarter as thick three quarters down |
| An ear's rim (or another thin part) shows through as a lit dot | keep the shapes over it at least the wander + 1 mm off it | About 4 mm with 3 mm wander. Keep Out moves only strand points: strands it lays on a thin rim still cut through it between their points |
| Shape too tight or too loose | `spread` (m around each guide), `clump` | spread ≈ the gap between guides; clump 0.4–0.7 |
| One smooth sheet (low detail in `compare`) | `clump` ↑, fewer and more varied locks; on dense guides (a converted mesh) `clumps={"size", "factor", "shape"}` | bangs and lengths 0.6–0.8; clumps 6 mm × 0.7, shape 0.8 |
| Slits up a fringe, skin showing through it | the clumps' `shape` ↑ (they gather nearer the tips), `factor` ↓ | shape 0.8, factor 0.6–0.7 |
| Bright dots through hair that has nothing behind it (the nape rising to a bun) | the clumps' `shape` ↑ | 0.5 instead of 0.3 |
| Every lock ends on one line, full to the tip: a block of clay | `thin` (amount, bias, clump_amount), `fade`; `trim` (m, random per strand) | blunt 0.1 / 1.8 / 0.02, fade 0.15; natural 0.3 / 1.3 / 0.12, fade 0.2 |
| A lock ends like a brush, or short clumps stick out along its inner edge | `hs.point_tips(hair)` afterwards (1.2.183) | length a third to a half of the lock, width 0.05 |
| Too clean, plastic | `frizz`, `noise` (real offsets, whatever the strand's length), then clumps and strays: frizz and noise alone only fuzz an even sheet | 0.3–1 mm, 0.5–2 mm |
| A big shape reads as a helmet | `layers=True`; `smoothness`, `density` ↑ on low-poly meshes | wander 12/4 mm straight, 24/7 mm crimped; smoothness 2, density 1–2 |
| Waves or curls | `curl` (m radius) | 2–6 mm |
| Stragglers | `strays(amount, frizz, noise, curl, trim)` | 2 per guide, a few mm of frizz; curl 1.5 mm (the default) on straight hair, the hair's own curl on curly hair: 4 mm coils each stray into a spring |
| Baby hair | `baby_hair(hairline_points, band, length, density, flow, fan)` | band 8–14 mm, length 8–15 mm, density 250,000–650,000 |

The hairline points follow the edge of the scalp: forehead, temples, round the ears, and the nape.
- **Baby hair lies along the skin:** each hair leaves it at a low angle and lies down in the `flow`
  direction (down by default), neighbours turning together by up to `fan` degrees. Change `flow` where
  the reference's baby hair runs another way, such as forwards at the temples.
- **Keep it smooth:** frizz and curl are capped at 10% of the length. More turns a 1 cm hair into a
  kink, and the hairline reads as stubble.
- **Judge it in a close-up of the hairline.** Baby hair is fine, so it barely shows in a full view at
  low density. Where it must read further away, add short hand-placed locks (a creased `strip` along
  the hairline with one column per hair) on top.

## 7. Check the strands
- **First check the shapes: `S.through_head()`** (1.2.114; by hand, Object > Hair Shapes >
  **Check Through Head**). Run it before you convert, and again before you trust `report`.
  ```python
  found = S.through_head()            # every group; or S.through_head(["Side L", "Side R"])
  for name, r in found.items():
      if r["through"] or r["rest"]:
          print(name, [(s.get("index"), round(s["deepest"] * 1000, 1)) for s in r["through"] + r["rest"]])
  ```
  - **Why `report` can't see it.** Keep Out Of Head sets every strand point that lies inside the
    head back out, 0.5 mm over the skin. Hair grown from a curve that runs through an ear then
    has no point inside the head: it lies ON the ear. `report` reads those strands, so `inside`
    is 0 and `off_cap` is 0. Observed on hair15: 282 of one section's 14,976 strands lay on an
    ear, their points 2 to 4 of 28 moved onto its skin. The check passed, and the pictures
    showed a dark brush on the ear's rim. Only the shapes still show where the hair was drawn.
  - It checks each curve as it is sampled, and each wall along its lock: every inner column of
    the wall's mesh, or with one segment the line half way between its two curves.
  - It returns, for each group, `curves` and `walls` (how many were checked) and two lists of
    stretches, `through` and `rest`. Each stretch has `curve` and `index` (the curve's place in
    the group), or `wall`, `between` (its two curves), `index` (their places) and `line` (which
    column); then `from`, `to` and `length` along the line from its root, `deepest`, and `where`
    (the deepest point, world). All in metres. Both lists empty: the group is clear.
  - **`through`:** the line goes into the head on its way up from its root. The stretch begins
    in the first half of the line, before the line has been 3 cm from the skin. This is the
    stroke rooted behind an ear. Place the strokes again with `S.place_sheet` (or draw them
    again with Stay Out Of Head on), make the curves and walls again, and check again. Rest On
    Body leaves such hair alone.
  - **`rest`:** hair that hangs and then runs into the body, such as a tail drawn through a
    shoulder. No Root Rise mends that: use Rest On Body, on the body the stretch is under
    (`S.rest(groups, body=proxy)` for what `S.through_head(head=proxy)` lists). Since 1.2.117 it
    takes the curves out and then the walls between them.
    - On a cut bust, rest on the proxy first and then on the head, then check against both. Rest
      again on a body that still lists something. Up to 1.2.126, a rest on the head could lift a
      wall that hung under the cut and put the hair into the proxy (section 3, "A cut bust needs a
      body under it").
    - A wall that is still in `rest` after Rest On Body has run on that body is one its report
      counted in `walls_left`. Running it again does not mend that wall. Its two curves lie
      either side of something thin (an ear) and neither could be brought over to the other's
      side (1.2.121 brings one over where that is sound), or they lie further apart than `push`
      can make up for: change the curves. See "A wall across something thin" in section 3.
  - What doesn't count: the first 2 mm of a line (`root=`), where the root lies at the cap; and
    a stretch that is nowhere more than 0.3 mm under the skin (`deep=`), which is hair lying on
    the skin. `deep=0` lists every stretch under the skin.
  - **Hair that passes an open edge is beside the head, not in it** (1.2.126). Under the skin
    means that the line got there through the skin, or is under it from its root on. This is the
    rule `report` counts strands by (section 2, "Hair that passes an open edge"), and it is the
    same code. On a mesh with an open edge (a bust cut off under the shoulders, an arm hole), a
    line that passes the edge and hangs behind the faces there is not listed. That holds however
    deep behind them it lies, and wherever its nearest point of the mesh is: on the edge or
    centimetres in from it.
    - Up to 1.2.125 each point was judged by itself. A point behind its nearest face counted
      when that face's nearest point lay more than 2 mm in from the open edge. Where a shoulder
      flares out towards the cut, hair hanging under the cut has its nearest point further in
      than that.
    - A mesh with no open edge is judged as before.
    - Still listed as before: a curve through a shoulder's skin, a lock end that dips into it, a
      wall line that crosses skin between two clear curves, and a root under the skin (`through`).
    - A line that goes in through the skin and runs on down past the cut has not come out. It
      is listed from where it went in to its end, however far below the cut that is. The rule
      does not know where the body under the cut would end.
    - **So against a cut bust the list is not the whole story.** Hair that only hangs under the
      cut, where the arm and chest would be, is not listed against the head. Check against the
      body under it too: `S.through_head(groups, head=proxy)` (see "A cut bust needs a body under
      it" in section 3).
    - Observed on one hair15 pigtail lock: a closed lock of 14 curves beside a shoulder, its
      last centimetres below the cut. It was rebuilt in background Blender from saved anchors,
      with the head and the body stand-in rebuilt from saved meshes. This was not run in the
      scene.
      - After a rest on the stand-in, 1.2.125 listed one wall against the head: 41.7 mm deep
        over 1.9 mm. No line of the lock is under any skin of the head there. 1.2.126 lists
        nothing, and nothing against the stand-in.
      - As made, the lock ends in the stand-in. Against the head, 1.2.125 listed 28 stretches
        and 1.2.126 lists none. No line crosses a face of the head. Their ends lie up to 45 mm
        behind faces under the cut, with nearest points up to 32 mm in from the open edge.
      - Against the stand-in, 1.2.125 and 1.2.126 list the same 28 stretches, line for line.
    - Tested on made-up meshes (`tests/through.py`, with the meshes of `tests/inside.py`):
      - The mesh is a bell that flares out to an open edge at its bottom. A closed lock of
        curves hangs beside it and ends below the edge. The wall between two of its curves runs
        15 mm behind the faces at the edge, with its nearest points 0, 3 and 8 mm in from the
        edge.
      - Nothing is listed, also with `deep=0`. 1.2.125 listed the wall at 3 and 8 mm.
      - The same lock moved in through the wall above the edge: one wall listed, 15 mm deep, and
        `report` counts a strand along it.
      - A root 3 mm under the wall gives `through`. A curve in through the wall and on down past
        the edge is listed to its end.
    - Cost: 98 curves in 7 closed locks, each with its walls.
      - Against a closed ball of 8,192 faces: 3.4 s, as on 1.2.125, with the same 196 stretches.
      - Against hair15's head (23,860 triangles, 604 open edges): 4.0 to 4.2 s, where 1.2.125
        took 3.4 to 3.8 s. 1.2.125 listed 297 stretches there and 1.2.126 lists 110.
      - Rays are cast only for a line with a point deeper than `deep` behind its nearest face,
        and only on a mesh that has an open edge.
    - Rest On Body judges by this rule from 1.2.127: see "A cut bust needs a body under it" in
      section 3.
  - `head=` checks against another mesh, such as a collision proxy. The default is the project's
    head. The menu entry checks the selected curves and groups, or every curve when nothing is
    selected, and selects the curves it finds.
  - Run on hair15's strokes and meshes exported from the scene, in a new project in background
    Blender, not in the scene: before the cure it found 1 curve and 1 wall behind one ear (the
    curve 7.7 mm under the skin, 1.3 mm deep) and 5 curves and 5 walls behind the other (58 mm
    of curve, up to 2.3 mm deep; 115 mm of wall lines). After the cure it found nothing, also
    with `deep=0`. A section of 17 curves and 16 walls took 0.1 s.
- **`hs.report(hair, head, cap=cap)`:**
  - The quick report checks the preview, sampling large sections. Before delivery use
    `hs.report(hair, head, cap=cap, render_density=True)` (1.2.99) on a saved copy. It checks
    every strand at render density, including children hidden in the preview. It restores each
    section's preview settings before evaluating the next. Check that `checked` equals
    `strands` and that each section has hair.
  - `inside` must be 0: no strand goes into the head.
    - From 1.2.122 a strand counts when it gets under the skin through the skin, or is under it
      from its root on. A strand end that hangs past a bust's cut, behind the faces there, is
      not counted (section 2, "Hair that passes an open edge").
    - If an older version left `inside` at 1 or 2 for strand ends beside a cut-off shoulder,
      run the check again on this version before changing the hair.
  - `off_cap` must be 0: every root is on the cap.
  - `backwards` should be about 0.
    As of 1.2.78 the check uses the Shapes collection on each object's live modifier, following
    a bake back to its source. A short lock can point straight at the roots of another section.
    Supply `shapes=` for imported strands or a bake whose source has been removed.
  - **Each strand is measured along its own lock** (1.2.175).
    - **What was wrong.** Up to 1.2.174 a strand counted as backwards when its tip lay nearer
      any root of its section than its root did. The built-in selftest showed it:
      - BabyHair: 410 of 928 strands backwards, with 0 inside and 0 off the cap.
      - Hair: 32 of 3,227.
      - At render density, Hair 371 of 28,121 and Strays 3 of 951.

      None of them was reversed:
      - Baby hair has no section, so it was measured against the fallback `shapes`, every lock
        of the style. Its strands lay beside the braid strands' roots on the cap at the nape.
      - The 32 were pigtail strands. Their tips end at the tie, where the braid strands start on
        the cap, 1 mm away.
      - The same happens wherever hair ends beside other roots: locks gathered into a tie, short
        nape hair in shingled rows, a strip that runs on into the next.
    - **The rule now** (`_LockPaths` in `hair_shapes.py`).
      - Each lock of the section is a path from its root. A curve runs from its first point. A
        mesh with a creased root edge runs over its edges from the root. A converted Hair Shapes
        mesh runs only along edges that step to a later loop (`hs_row`), so the shared tip of a
        fan is no shortcut back up a long column.
      - A strand is measured against the one lock its points lie nearest, past that lock's
        radius. It counts as backwards when its tip lies further back along that lock than its
        root.
      - It is judged only when all of these hold:
        - its points lie, on average, within 20 mm of that lock past its radius
          (`DIRECTION_REACH`);
        - neither end lies more than 4 mm and half the lock's radius back past the lock's root
          (`DIRECTION_BEFORE`);
        - its further end gets past twice that, the root zone;
        - its ends lie apart along the lock by at least half of how far apart they lie.
      - Every condition reads the root and the tip alike. So any strand that is judged is also
        judged when turned round, and then counts as backwards. A real reversal is never passed.
    - **What `report()` returns.**
      - `backwards` (an int, as before) is now a count among `direction_checked`, the strands
        that were judged.
      - `direction_unjudged` (when any) counts the strands no lock lies along: across a lock,
        away from every lock, or only in a root zone. They are counted neither way.
      - When nothing could be judged, `backwards` is **None** and `direction` says why, starting
        "untested: ". A REPORT line is printed. Never read None as 0. The reasons:
        - baby hair (`baby_hair()` tags it `hs_baby_hair`, and its bakes keep the tag through
          `hs_source`): it grows from no lock;
        - a section with no lock;
        - no shapes at all (pass `shapes=`);
        - no lock of the section lies along the strands, as with strands checked against the
          wrong collection.
      - Hair Inside Head? (6 Check) names untested objects in an INFO line ("Direction untested
        in 1 ...: BabyHair"). On an object's own line it says "direction untested", or "direction
        measured on N" when some strands were not judged. Untested is no error, and the first
        line stays green.
    - **The selftest scene** (built by `--selftest` with its renders left out):
      - Hair: 0 of 3,225 judged, 2 not judged.
      - Strays: 0 of 317.
      - BabyHair: untested.
      - At render density: Hair 0 of 28,088 judged (33 not), Strays 0 of 947 (4 not).
      - Imported copies of that hair with every strand turned round: 3,225 of 3,225 and 317 of
        317 counted backwards. Turned round one by one, every judged strand of Hair, Strays and
        an untagged copy of BabyHair flips its verdict.
    - **Cost.** `report()` on those three objects took 0.86 s where 1.2.174 took 0.43 s. At
      render density it took 13.3 s where 1.2.174 took 10.6 s (inside checks included; background
      Blender, one thread).
    - **Tests: `tests/direction.py`.** Run it with
      `blender -b --factory-startup --python-exit-code 1 -P tests/direction.py`. It runs on
      made-up scenes, with no picture, and peaks at about 240 MB.

      | Scene | 1.2.174 | 1.2.175 |
      |---|---|---|
      | Six locks gathered into a tie, three braid strands starting 1 mm from where they meet | 54 of 117 backwards | 0 |
      | Three shingled rows of 15 mm nape locks, each row rooted 0.5 mm past the tips above | 244 of 468 | 0 |
      | Two strips, the second rooted 1 mm under the first's tips | 0 of 10 | 0 |

      - In each of those scenes, a copy with every strand turned round counts every judged
        strand.
      - A fan whose long column hooks back up to the shared tip: measured along its loops, a
        piece up the hook runs forwards. By the shortest way over the mesh it would read as
        reversed (167 mm against 37 mm to the column's last vertex).
      - Baby hair under a nape section swept up from the hairline: untested, also its bake. An
        untagged copy counts 11 of 740 (1.2.174: 361), with 729 not judged.
      - An empty section, a missing collection, strands 20 cm from the lock and a strand across
        it: each untested, with its reason.
      - An imported copy with every third strand turned round: exactly those that are judged,
        27 of 80. A bake turned round, found through its source: every judged strand.
    - `tests/check.py` has the new pop-up lines. In `tests/density.py`, `test_section_roots`
      checked strands against the wrong collection and expected `backwards` > 0: they are not
      reversed. It now expects `backwards` None ("untested: no lock of ...").
    - Passed unchanged: `tests/inside.py`, `hidden.py`, `gather.py`, `through.py`, `rest.py`,
      `tie.py` and `move.py`.
    - **Limits.**
      - Baby hair from before 1.2.175 has no tag. It is judged like imported strands. A
        hair rooted well inside a lock that runs the other way, reaching past its root zone, can
        still count: the 11 above. Give such an object the tag
        (`ob["hs_baby_hair"] = True`) and it is untested.
      - A strand short enough to stay in its lock's root zone (about 1 cm, more on a thick lock)
        is not judged either way, reversed or not. `direction_unjudged` counts it.
      - Strands that Volume or Layers take more than 20 mm past a lock's radius are not judged.
      - A Bezier lock is read along its control points, as before.
      - Not run: a real groom, the scene, Check by hand in a window, any render. The built-in
        selftest with its renders is yours to run.
  - **Hidden hair, cap or head (1.2.119): leave them hidden, `report()` and `coverage()` read them.**
    - What Blender 5.3.1 does, measured in background on a small test head: it does not evaluate
      an object that is disabled in viewports (the monitor icon), or that is in a collection that
      is disabled in viewports or excluded from the view layer. Such a hair object has 0 strands
      to read and such a mesh gives no mesh. An object with only its eye off, or in a collection
      with its eye off, is evaluated as usual.
    - Before 1.2.119 that went wrong without a word. `report()` on a disabled hair object returned
      `{"strands": 0, "checked": 0}`. `coverage()` counted disabled hair as no hair (all bare),
      and in a file reopened with the cap disabled it found no hair over the cap (bare 1.0
      where 0.9986 was right: the cap's `matrix_world` is identity then). With the cap or the head disabled `report()` raised
      `Cannot get a mesh from object`.
    - Now both enable what is disabled while they read it (the object, or the collection it is
      in), and put every switch back as it was, also when they stop on an error. The results were
      the same as with everything shown, before and after reopening the file, for: the hair object
      disabled, its eye off, its collection disabled, its collection's eye off, the head disabled,
      the cap disabled, and `render_density=True` in each of these. An object's eye that was off
      under a disabled collection was still off afterwards.
    - **A hair object in a collection that is excluded from the view layer (its checkbox) is not
      read, and the result says so:** its entry in `report()` is
      `{"strands": None, "checked": 0, "unread": why}`, and `coverage()` returns
      `"unread": [names]` and counts the scalp under that hair as bare. Either is no result:
      include the collection, then check again. The tools do not include it for you: in the test,
      excluding a collection and including it again turned an object's eye back on.
    - The hair is evaluated while it is read, at the viewport's density (at render density with
      `render_density=True`): that takes the time and memory that showing it takes.
    - Not run: in a session with a window open, and on the real head. Whether a viewport draws the
      hair in the moment it is enabled was not observed.
- **A viewport picture shows the viewport share, not the hair that renders.** A screenshot or an
  offscreen draw of the viewport shows a tenth of the children by default (`viewport=0.1`). Don't
  judge how thick the hair is, or whether scalp shows, from such a picture at the working share.
  - Observed on hair15 (1.2.107/1.2.108, share 0.1, Strand Layers 12 × 24): every viewport picture
    showed a tenth of the children. Black scalp hair looked see-through and was taken for thin
    hair. At render density the same six scalp sections (63,936 strands) were solid.
  - The add-on's own pictures (`look`, `compare`, `sections`) are Workbench renders, so they show
    every child whatever the share. Tested on made-up hair (1.2.110, `tests/density.py`): the
    picture is the same at share 0.125 and at 1, and changes when the children are cut. `look`
    prints how many strands it pictures, and `compare` and `sections` print that their picture
    shows all the children. A render evaluates all hair that renders at full density, hidden in
    the viewport or not: count first, and hide from renders what the picture doesn't need.
  - With Strand Layers the viewport shows at least one strand per layer1 copy, whatever the share, unless
    Light Preview is on (1.2.177, "Light Preview for Strand Layers" in the Gotchas).
  - **Count first: `hs.strand_counts(hair_objects)`** (1.2.110; in the panel, Use > Count Strands
    for the selected hair). It prints, biggest first, each object's guides, children per guide,
    the strands it renders and what the viewport shows of them at the share set now, then the
    total. It returns `{"strands", "shown", "objects": {name: {...}}, "uncounted"}`.
    - It doesn't evaluate the children. It counts the guides on a stand-in copy that runs Shapes
      to Hair alone, and multiplies by Layer 1 × Layer 2, or by 1 + Amount for Duplicate. The hair
      itself isn't touched: hair disabled in viewports or in an excluded collection is counted
      too, and every visibility flag stays as it was. (Before 1.2.110 `game_budget` counted hair
      that was disabled in viewports as no strands.) Hair disabled in renders is counted like
      any other: leave it out of the list if it won't render.
    - Since 1.2.173, hair that the viewport shows with the very stack that renders has its guides
      read off its own strands instead of a stand-in. The numbers are the same, and counting each
      new section of a large groom no longer evaluates all the other hair. See "Counting a section
      reads it in place" in the Gotchas for when it applies, and `in_place=False` for the stand-in.
    - Hair without Shapes to Hair first has its own curves as guides: a `bake_guides` copy counts
      its curves times the children, and flyaways or a bake with `follow` count their curves.
    - Keep Share, Clear Of and custom modifiers can change the count, so such an object is listed
      as not counted, with the reason, and left out of the total. For the two filters `at_most`
      is the count before they remove anything. `evaluate=True` counts those objects at render
      density, one at a time, also on a stand-in.
    - Observed on hair15, counting by hand the same way (the guides with only the first modifier
      shown, times the children) before this function existed: 0.2 s for 63 sections, and
      1,008,576 strands in all. A 1.5 cm band along a hairline had 365 guides and 105,120
      strands. Each of 13 small pointed locks had 6,000 to 47,000. Each quarter of the scalp had
      31 to 55 guides and about 9,000 strands. So the count can be far out of balance with what
      a section covers, and no picture at the working share shows it.
    - `strand_counts` itself has only been run on made-up hair (`tests/density.py`: 11 guides,
      24 strands a guide). There its counts equal the evaluated strand counts for Duplicate,
      Strand Layers, no children, `hair()`'s default modifiers, a bake, a `bake_guides` copy, a
      bake with `follow`, and hidden hair.
  - **A viewport picture at render density: `hs.render_density(objects)`** (1.2.110), a `with`
    block. Inside it the given hair shows the modifiers that render and all its children; after
    it every share and modifier is as before, also when the block fails.
    ```python
    with hs.render_density(section_objects) as shown:   # prints the share it uses
        ...                                             # take the viewport picture here
    # shown: {"share", "strands", "render_strands", "full"}
    ```
    - `max_strands` (default `hs.RENDER_DENSITY_STRANDS`, 100,000) guards the machine. If the
      objects would show more, the share is lowered for the block to the highest one that fits,
      and it prints `NOT full density` with the share used. Then picture fewer sections at a time,
      or raise `max_strands` knowingly. `max_strands=None` is no guard.
    - It counts with `strand_counts`, and only the objects you give it: other hair in view keeps
      its own share. Hidden objects stay hidden. Hair that can't be counted is refused under a
      guard (ValueError, nothing changed); filtered hair is counted as if nothing were removed.
    - Observed on hair15 with a 4 GB card and 16 GB of RAM: 64,000 to 77,000 strands at full
      density drew in about 20 s a view. About 400,000 strands at full density at once took
      Blender to 8.4 GB and crashed the graphics driver. A background Cycles render of the whole
      head (about 1,000,000 strands) passed 6.3 GB while still evaluating and had to be stopped;
      after the children per guide were rebalanced the same head renders about 320,000. The
      default of 100,000 lies between the 77,000 that drew and the 400,000 that crashed; nothing
      in between was measured.
    - Tested on made-up hair in background Blender only (`tests/density.py`): the share it picks
      shows no more than `max_strands`, the next share up shows more, and everything is restored
      after the block, also when it fails. No test draws a viewport.
- **Render the same views again** from the reference cameras, at the references' size, with at
  least 64 samples. Show before and after side by side, plus close-ups of the hairline, a clump and
  a braid tip.
- **Measure every view again with the render:** `hs.compare(cam, hair_objects, "cmp.png", render="front.png")`.
  As well as the outline, it now gives:
  - **solid:** how much of the reference's solid hair yours covers;
  - **detail:** the light and dark within a few mm (clumps, the gaps between them, strands), against
    the reference's, for each part and for the bangs' ends. Under about 0.7 reads as one smooth
    sheet; aim for 0.8–1.2;
  - **colour:** lightness top, middle and bottom. Get it within about 0.05 of the reference.
- **Look for:**
  - a scribbled seam where two sections meet: they cross instead of lying one over the other
    (`stack` them, and check with `sections`);
  - scalp showing through (more or wider locks, more overlap);
  - one even sheet (vary the locks, more clump);
  - stiff tips, or every lock ending on one line (`thin` and `fade`, see Ends);
  - fuzz everywhere (less frizz, fewer strays).
- **If it's wrong, fix the shapes and convert again.** The modifiers only refine what the shapes say.

## 8. Hand it over: hand edits, bake, export
The hair is for a game engine, and sometimes for cut-scenes rendered in Blender. A person may finish
it by hand, so leave every stage editable, and bake only at the end.

| Stage | What can be edited | How |
|---|---|---|
| Live (after `hair()`) | the locks | Edit mode on a lock: move points, Alt+S for radius. The hair follows at once |
| Guides | the guides, by brush | `g = hs.bake_guides(hair, cap)`. Comb them in Curves Sculpt mode; the children, clumps and frizz stay live on top |
| Baked | every strand, by brush | `b = hs.bake(g or hair, cap)`. Plain hair curves on the cap, with its surface and UVs set for the sculpt brushes |

Bake onto the cap, not the head: the roots are on it, and the sculpt brushes then add and move hair only
where hair grows. After brushing, run `report` again: a brush can push strands into the head.

- **Nothing is lost:** each bake keeps its source, hidden. `hs.unbake(b)` removes the bake and shows the
  source again, so you can change the locks or the guides and bake again.
- **Count at render density.** Keep a low viewport share while working. Baking and Alembic export use
  the full count for both Duplicate and Strand Layers. At a 12.5% preview, a 3 × 8 layered lock with
  11 guides shows 33 strands but bakes 264. Export with `guides=True` includes the 11 guides separately.
  - `hs.strand_counts(hair_objects)` (1.2.110) gives each object's render count without evaluating
    the children, and `hs.render_density(objects)` pictures hair at render density under a strand
    limit. Both are described under "Check the strands" above, with what was seen on hair15.
- **Cut-scenes in Blender:** `hs.follow(b)` makes baked hair follow the head as it deforms (armature, shape
  keys). Tested: a 1 cm lift of the head moved the roots by exactly 1 cm.
- **Fit the game budget first:** `hs.game_budget(hair_objects, 50000)`.
  - With Strand Layers the budget cuts Layer 2 first to preserve the coloured streaks. Only a tighter
    budget cuts Layer 1. Each guide keeps at least one strand, and baked strands take a fixed share.
  - **Balance the sections before the budget.** The cut is proportional: a section with ten times
    the strands of another still has ten times as many afterwards. Run `hs.strand_counts` first
    and even out the sections by their guides or Layer counts. Observed on hair15: a 1.5 cm band
    along a hairline had 105,120 strands while each quarter of the scalp had about 9,000, and a
    proportional cut would have kept that.
  - The strands are counted with `strand_counts` (1.2.110): sections with Duplicate or Strand
    Layers from their guides and children per guide, also when they are disabled in viewports.
    Clear Of, Keep Share and custom modifiers can remove strands, so those sections still get a
    full count at render density, one at a time on a stand-in copy. Keep the viewport share low
    while setting a budget.
  - It cuts every object's children together, keeping their proportions, to about 50,000 strands
    rendered: Epic's MetaHuman head hair at LOD0 (25,000 at LOD1).
  - It widens the strands a little so the hair keeps its cover.
  - It's only modifier values, so it stays editable, and it's what you brush and bake.
  - Then measure with `compare` against the full hair. On Hime, 266,000 strands cut to 51,000 lost 1.5%
    of "solid" (93.4% to 91.9%) and kept the bangs' detail. The braids, at a tenth of their strands, read
    slimmer.
- **Game engine:** `hs.export_groom(hair_objects, "hair.abc", surface=cap)` writes an Alembic groom to
  Epic's "Alembic for Grooms" schema. Blender's own Alembic export writes none of the groom attributes,
  so it builds them on the curves first. Blender then writes them as the file's arbitrary geometry
  parameters.
  - **One curves object:** every strand carries `groom_group_id`, one group per material. Unreal gives
    each group its own material slot, takes at most 15, and runs its passes per group.
  - **`groom_root_uv`:** each root's UV on the cap (the head's UVs). Without it, Unreal invents a
    spherical projection, and root-to-tip or scalp-wide material effects come out wrong.
  - **Guides:** the locks' guides go in too, thinned to 2,000 and tagged `groom_guide`, to drive
    Unreal's hair simulation.
  - **Width and version:** `groom_width` per point (the diameter) besides the native widths, and
    `groom_version_major`/`minor` 1/5 on the object.
  - **Points:** each strand keeps only the points it needs to stay within 0.2 mm of its shape, at
    most 64 (Unreal cuts curves past 255). Don't thin harder: Unreal draws straight segments between
    points, and too few read as angular.
  - **Units and placement:** all in centimetres, roots first, transforms baked in, so the character
    needn't stand at the origin. Points are written as Blender's (x, −z, −y), so Unreal's default
    groom conversion lands them as (x, −y, z), the same as an FBX. Plain Blender points arrive lying on
    their back and mirrored.
  - **Straight segments:** strands are written as poly curves. Blender's default Catmull-Rom curves
    carry knots that Unreal's importer miscounts ("Computed number of knots would exceed the number
    available").
  - **Nothing unapplied:** only the evaluated hair is written, so no live modifier reaches the file.
    People report unapplied interpolation crashing Unreal.
  - **What it prints:** strands, guides and points per group, with a warning when over the budget.
    About 2 minutes for a 50,000-strand head.
  - **In Unreal:** import the .abc as a Groom with the default conversion settings, then bind it to
    the head's skeletal mesh. Set up LODs and physics there. Tried in Unreal 5.9 on 2026-12-02 with the
    oni Hime (48,574 strands): it imports cleanly, and Unreal's Hair Card Generator made cards from it that
    sat within 3 mm of the Blender hair. Binding, physics and LODs aren't tried yet.
  - **Cards from strands in Unreal:** the generator keeps loose hair's outline but makes it thin and
    see-through, and braids lose their weave entirely (the back braid became a flat ribbon). Don't offer
    it as the way to make game hair from braided or styled hair. It needs PyTorch (about 5 GB) installed
    into the project.
  - **Live objects:** it works on them too, so a person's edits don't need baking just to export.
- **For a person, the add-on:** `scripts/` is also a Blender extension, "Hair from Shapes".
  - Build it with `blender --command extension build --source-dir <this skill>/scripts --output-dir <dir>`.
  - Install the .zip from Preferences > Get Extensions > Install from Disk.
  - The sidebar (N) gets a Hair tab with tubes on and off, Hide (the shapes), Stack Sections, Delete Section, Grow Hair
    (1.2.147: a menu of every section, drawn or lock, in place of Convert Section and Strands from Hair Shapes;
    its settings in the redo panel), Bake Guides, Bake Strands, Unbake, Follow Head and Export Groom.
  - Its **Hair Material** panel edits the active hair's material (with no hair active, the one new hair gets):
    the strand colours (a colour ramp: each strand picks a stop, the gap after a stop is its share), Streaks,
    Clumps, Brightness, Seed, the Root to tip ramp (a stop's alpha is how much it covers) with Gradient length,
    Strands (`tip_share`) and Stagger, and the gloss (model, roughness, reflection...). New makes one, or a copy
    of the one shown, and puts it on the active hair and every other hair selected with it (both side locks at
    once) and on their strays (1.2.158); the name field under it names the copy. Make Controllable rebuilds an older hair material with these
    settings, keeping its look; Update Material gives a hair material from before 1.2.27 Strands and Stagger.
    Every setting is a node of the material (two colour ramps and three small node groups), so the Shader
    Editor shows the same numbers.
  - Sections stack in their collection order, the first nearest the scalp.
  - One section is one hair object with one set of settings. So when a person brings in their own
    shapes as several objects (cards from a hair-card app, say), give each object its own section
    collection and its own hair object, so each can be tuned on its own. Don't convert them as one.
  - **Hair cards from a card app** (cards modelled there, imported as meshes) are the best way for a
    person to shape hair: they control the shapes directly, and the cards convert cleanly. The add-on's
    **Cards to Hair** (selected card objects; `hs.cards_to_sections`) creases the roots and gives each
    object a section and a hair object. When the person refines the cards and imports them again, the
    same button swaps the new mesh into the old section, so the hair and all its settings stay.
  - Imported hair cards: crease each card's root end. A card app usually puts the root at the top of
    the card's UVs (V = 1), so use that, not distance to the scalp: hair lying on the head has both
    ends near it. Find a card's ends from the UVs too: they're the sides along which V stays
    constant. The two shortest sides fail on square grids and on short, wide cards, where the crease
    then lands on a long side edge. Check each converted piece. **Flip Roots** (`flip_card_roots`)
    swaps root and tip on every card in the selected objects.
  - A mesh lock gives a guide per lengthwise edge, a millimetre or two apart, so its clumps (one per
    guide) are tiny. For bigger clumps use `big_clumps(hair, size)`. The Clump modifier's own guide
    map spaces clumps by root, and a lock that fans out from a narrow parting then becomes one clump.
    `thin_tips(..., clump_amount=)` then gives each clump its own length. For long, sparse locks, use
    few children (about 6–15), big clumps, and per-clump lengths.
  - Points per Guide (24 by default) must follow the lock's bends: roughly a point every 1–2 mm
    where it turns sharply. Braid cards that weave over and under every few millimetres need 100+
    (120 for 14 cm cards). With 24 the strands cut straight across the weave, and the braid reads as
    stacked blocks. Lower the children to keep the points down.
  - Tubes On draws each curve lock's tube with a modifier (`AO Lock Tube`, marked `hs_preview`), and
    the conversion drops those tubes. Before 1.0.3, tubes were a bevel that turned the lock into a
    mesh, and live hair from those locks went to zero strands. `preview()` and the add-on's Tubes button
    switch old bevel tubes over.
- **Hand the .blend over ready to open:** a person finishes the hair in it.
  - Save the render lights and world in it, in a Lights collection, rather than adding them only
    in a render script.
  - Put back anything you changed in the viewport for pictures, such as the selection outline or
    overlays.
  - Leave the shapes as bare curves and wireframe slabs (tubes off), with their collection hidden
    (the add-on's Hide). Put helper meshes (a keep-out shell, say), reference cameras and empties
    in a Helpers collection hidden at the collection level: hiding objects one by one comes undone
    with Alt+H. The hair still reads hidden objects; check the strand count is the same after. The
    hair cap stays as it is: a wire, never rendered.
  - Fill in the add-on's fields on the scene: `hs_shapes`, `hs_surface` (the head), `hs_cap` and
    `hs_material`.
- **Heavy hair:** a whole baked head is hundreds of thousands of curves. Bake and brush a section at a
  time, and brush guides rather than strands where you can.

## Gotchas
- **Transforms:** apply the head's and every lock's. Lengths are metres.
- **Preview off before converting.** A bevel on the curves, or their preview material, gets into the hair.
- **Bundled Trim:** it defaults to Replace Length, which makes every strand 1 m. `hair()` turns that
  off. If you add Trim yourself, do the same.
- **Not attached until baked:** live hair is parented to the head, not attached to its surface. For an
  animated head, parent it to the head bone, or bake and `follow` it.
- **Bundled Frizz and Noise:** their Cumulative Offset defaults on, which adds the offsets up along a
  strand, so a long braid drifts centimetres off its lock. `hair()` turns it off. If you add them
  yourself, do the same.
- **Rendering:** look-dev in Cycles. Hair reads by its highlights and clumps, not its colour, so use a
  key light and a rim light.
- **EEVEE:** it can't draw the Principled Hair BSDF or the Hair BSDF; the Blender manual lists both as
  unsupported. So `hair_material` gives each material two outputs: the hair BSDF for Cycles, and for
  EEVEE a Principled BSDF in the same colour with a little Translucent BSDF, per-strand variation and
  the strand's thickness. Call `hs.eevee_branch(mat)` on a hair material made another way. For EEVEE
  renders, `hs.eevee_hair_settings(scene)` draws curves as Cylinders (Blender 5.0+), which shade as round
  strands where Strip shades as flat ribbons. It also turns on raytracing. Cylinders are much heavier
  than strips, so mind the viewport limit below and save first.
- **Black hair renders grey:** under a bright world, the highlights of hundreds of thousands of
  strands add up. If `compare` says yours is lighter, darken the colour, raise the roughness, or
  dim the world and fill, then measure again. Low samples make it worse.
- **GPU memory:** call `hs.gpu(scene)` before rendering. It picks one backend (OptiX first). With
  several backends or the CPU ticked in the saved preferences, a full head (250,000+ strands) runs a
  6 GB card out of memory.
- **Viewport:** a full head is around 250,000 strands and 10 million points. Switching the viewport to
  Material Preview with all of them shown crashed Blender 5.3 (in EEVEE) on a 6 GB card. `hair()`
  shows a tenth of the children in the viewport (`viewport=0.1`); renders always get all of them. Keep
  the viewport under about 1–2 million points. The add-on's Viewport slider sets it on every hair object.
  With Strand Layers the share can't go under Layer 1 strands a guide unless the hair has Light Preview on (1.2.177).
  `hs.strand_counts` counts what renders without evaluating it, and `hs.render_density` shows it in
  the viewport under a strand limit (see "Check the strands").
  Baked strands are all real, so bake and brush big sections one at a time.
- **Older grooms keep their node groups** (1.2.166). The add-on's node groups carry a version (`hs_version`).
  - Up to 1.2.165, Grow Hair found a group only by its exact name. When the group under that name was older, it
    was renamed "<name> (vN)" and the new one was built under the name. This applied to AO Keep Out Of Head,
    HS Strand Layers, HS Volume, AO Shapes to Hair, AO Even Roots, the hair material's groups, AO Bun Shape and
    AO Braid Weave.
    - So a new project in a file with an older groom changed every older hair object's modifiers, hidden ones
      included: they showed the new name on their old group.
    - Anything that found the group by its name got the new one.
    - HS Thin Tips, HS Clear Of and HS Clump Map were rebuilt in place instead. That changed the older hair itself,
      and Thin Tips lost its modifiers' settings.
  - From 1.2.166, an older group keeps its name, its contents and its modifiers.
    - The new group is built beside it with Blender's number: "AO Keep Out Of Head.001".
    - Later grows, other projects and the file opened again all reuse it: `hs.current_group(name, version=...)`
      takes the plain name first, then the lowest number.
    - Only this file's own groups of the right kind count, never linked ones. A "(vN)" name always counts as old.
    - AO Shapes to Hair whose Even Roots inside is older is not patched any more. A new AO Shapes to Hair.001 is
      built.
    - The Settings panel, the Viewport slider, strand counts and the cap and version checks read the numbered
      names as the plain ones.
  - Older hair moves to the new group only when you ask, one object at a time: `hs.update_keep_out(hair)`,
    `hs.strand_layers`, `hs.fill_volume`, `hs.thin_tips`, `hs.big_clumps`, `hs.update_hair_material(mat)`
    (the panel's Update Material), a bun's covering, `hs.taper_roots(hair, stagger=...)` over 0 (1.2.172, HS Root
    Taper), `hs.light_preview(hair)` (1.2.177, HS Strand Layers 3 to 4, every input kept), or growing that section
    again. Each one keeps the settings it always kept.
  - Files changed by 1.2.123–1.2.165 keep their "(vN)" names: 1.2.166 renames nothing, so rename them back by
    hand if you need to. First give the newer group a numbered name, then give the old group its name back.
  - Blender leaves a group with no users out of a save, as with any data: an old group that every hair has moved
    off is gone after saving.
  - Limitation: a group you duplicated yourself (".001") that still carries the current `hs_version` counts as
    current when the plain name holds an older group, edits and all. Rename a copy you edit.
  - `tests/group_reuse.py`: a made-up file with an older groom grown and then made older, and a second project
    grown beside it. Every old group keeps its name, contents and modifiers, and the new hair gets the .001
    groups, reused after a save and reload. On 1.2.162, 28 of its checks fail.
- **Growing section after section** (1.2.170). Each Grow Hair used to take longer than the one before it.
  - The cause, in Blender 5.3.1: every hair object reads its section's collection. Blender then evaluates all the hair
    of the file again at the next update after any of these, even when nothing about the hair changed:
    - an object's hide_viewport, hide_render or hide_select is set, on any object, even to the value it already has;
    - any datablock is removed (an object, a mesh, a material, a node group), even an unused one;
    - Display As or Disable in Renders is changed on an object inside a section's collection.
    Hiding with the eye (`hide_set`), renaming, parenting, linking, new data, collection visibility and edits to other
    meshes do not do it.
  - Up to 1.2.169, Grow Hair on a drawn section ran Build Meshes and Confirm as two operators. Blender evaluates the
    scene around every operator called from Python. The first one also made orange preview objects, which the second
    set unselectable, recoloured and stripped of their material. So every older hair object was evaluated three
    times per grow.
  - From 1.2.170, the steps of both operators run in one pass (`shape_tools._build_and_confirm`). They are the same
    steps on the model, in the same order, and each mesh object is made once, already confirmed.
    - A mesh object you renamed, or gave a material or a modifier, still takes over the new mesh that replaces its mesh.
    - The Build Meshes tab and its two buttons are unchanged.
  - Two more flags are now set only when they change: a mesh's selectability when a preview is confirmed
    (`meshes.sync`), and the stand-in's hide_viewport in `hs.strand_counts`, which used to evaluate all the hair
    once more inside each call.
  - What still evaluates all the hair again, once each, because the result needs it:
    - a grow that builds new meshes (they stop rendering: Disable in Renders);
    - growing a section again (its old hair is removed);
    - each `hs.strand_counts` call that counts on a stand-in (the copy is removed). Since 1.2.173 a section shown in
      the viewport is read in place instead: see the next note;
    - hiding a group with the Hair Shapes eye (its curves and meshes are disabled in viewports).
  - New hair is first evaluated at the scene's Viewport share (default 0.1) until a script sets its own with
    `hs.strand_layers(..., viewport=...)`. That costs one evaluation of the new section only, and it does not grow
    with the project. Since 1.2.182 Grow Hair can make it at a share of its own: see Own Viewport Share.
  - The project's text and mesh coordinates are written a few times per grow. That grows slowly with the project:
    about 0.03 s per grow at the first section and 0.06 s at the twelfth, in the test below.
  - Measured on a made-up head (6 sections of about 100 curves at Viewport 0.1, one thread), growing as a groom script
    does: Grow Hair, a material, Strand Layers, `strand_counts` twice, and the eye.
    - Grow Hair took 6.7 s in all, against 2.8 s now. With everything else, the loop took 14.7 s against 8.2 s.
    - The older hair was evaluated 3 times per grow, and is now evaluated once.
    - The cost still grows with each section, but its slope is about a third of what it was for Grow Hair, and half
      for `strand_counts`. Not measured on a real groom.
  - `tests/grow_speed.py`: two projects with the same groups on one head, one built the old way (the two operators)
    and one in one pass. Their meshes match exactly: vertices, faces, attributes, properties, names, collections,
    visibility, display, materials and modifiers. So do the written project and mesh texts, after a first build and
    after an edit that replaces a mesh the user renamed and gave a material and a modifier (kept). The hair grown on
    them has the same stacks, settings, strand counts, flags and material. Grown section after section, the older
    hair is evaluated once per Grow Hair (3 times the old way), once for the eye, and since 1.2.173 never in a
    `strand_counts` call (once per call on a stand-in).
    It prints the times of both ways. Run it as well as `tests/grow.py` and `tests/group_reuse.py` (older node groups).
- **Counting a section reads it in place** (1.2.173). A groom script counts each new section once or twice
  (`hs.strand_counts([hair])`) to keep it under a budget. Each count took longer than the one before.
  - The cause: up to 1.2.172 every count made a stand-in copy of the hair, read its guides, and removed it.
    Removing any datablock makes Blender 5.3.1 evaluate all the hair of the file again at the next update (see
    the note above). So the cost of one count grew with the whole groom, not with the section counted.
  - Now, by default (`in_place=True`), a section's guides are read off its own strands where that gives the
    stand-in's answer exactly. The strands its viewport evaluates are divided by what each guide shows at the
    viewport share (`_shown_per_guide`, rounded in single precision as the nodes round it). The rest of the count
    is unchanged: guides × children per guide.
  - It applies only when all of these hold. Otherwise that object is counted on a stand-in, as before:
    - Shapes to Hair comes first, and the stack has at most one child generator: Strand Layers of a version checked
      against `_shown_per_guide` (`SHOWN_LAYERS_VERSIONS`, now 3 and 4), or Duplicate;
    - every other modifier that renders keeps every strand (the list `strand_counts` already used): no Keep Share,
      Clear Of or modifier the add-on doesn't know;
    - every modifier is shown in viewports exactly when it renders. A filter shown only in viewports, or children
      only in renders, goes to a stand-in;
    - the object is in Object Mode, not disabled in viewports, and Blender evaluates it. In a collection that is
      excluded from the view layer or disabled in viewports it is not evaluated. Its eye, or its collection's
      eye, may be off: such hair is still evaluated;
    - the depsgraph is the viewport's, and the strands divide evenly by what a guide shows.
  - **Nothing is read from an earlier evaluation.** Each object read in place is tagged for update first, so its
    strands are evaluated again from its settings and its section as they are at the call. That evaluates the
    counted object once, and no other hair. Right after Grow Hair, a material or Strand Layers the object is due
    for that update anyway. Nothing is stored between calls.
  - The returned numbers, the printed table and every visibility flag are as before. No object or datablock is
    made or removed for an object read in place. `in_place=False` counts every object on a stand-in as up to 1.2.172.
    `render_density`, `game_budget` and Check > Count Strands count the same way.
  - Measured in background Blender, one thread, on made-up hair: 12 sections of 8 locks, each 176 guides × 6 × 10
    copies at a viewport share of 0.5 (10,560 strands, 5,280 shown each), counted twice after each grows.
    - On stand-ins: each count took 1.0 s at the first section, 3.7 s at the sixth and 6.8 s at the twelfth, 101 s for
      the 24 counts. Every older section was evaluated once per count.
    - In place: 0.51 to 0.96 s at every section, 13.8 s in all, and no older section evaluated. There each count
      re-evaluated an unchanged section (the tag above); in a groom script the section has just changed.
    - All twelve counted in one call: 16.7 s on stand-ins, 6.9 s in place.
    - Both ways gave the same guides, strands and shown strands for every section.
    - `tests/grow_speed.py` (4 small sections): no count evaluates the older hair. A count on a stand-in evaluates it
      once.
  - `tests/density.py`, `test_in_place`. These must give the stand-in's numbers in place, and hand the right objects
    to a stand-in:
    - Layers, Duplicate, Layers after Duplicate, and `hair()`'s default stack at 16 viewport shares from 0 to 1
      (0.0625, 0.19, 0.3125, 0.56 and 0.95 among them). Each object's `shown` equals its evaluated strands.
    - After live edits: new Layer counts, more guides per lock, a lock added to the section, moved and removed.
    - Fallbacks: children only in renders, a Keep Share only in viewports, a Keep Share that renders (uncounted as
      before), disabled in viewports, an excluded or disabled collection, an older Strand Layers, and Edit Mode.
    - Strands that don't divide evenly.
    - Counting one object three times among 21 other shown section hair objects: 3 evaluations (that object) in
      0.024 s, against 75 evaluations in 0.33 s on stand-ins.
    - No visibility flag, setting or datablock is left changed.
  - **Limits.**
    - A count read in place costs one evaluation of the counted object at its viewport share. On a section shown at
      share 1 that is a full evaluation of its strands. A stand-in only ran Shapes to Hair, but its removal then
      evaluated every section anyway.
    - Duplicate is Blender's bundled node group and carries no version. A copy of it edited to make another number
      of children in the viewport than `_shown_per_guide` expects would be counted wrongly when the result still
      divides evenly. Such a copy is wrong for `strand_counts` already, which multiplies by 1 + Amount.
    - Strands a "count-keeping" modifier did remove would show as an uneven division and go to a stand-in, which
      does not see them either.
    - Not run on a real groom. The groom script's pattern (Grow Hair, a material, Strand Layers, two counts) was
      measured only on the made-up sections above.
- **Reference trees kept** (1.2.176). Project On Reference, `S.reference_path` and the warm-up when a reference is
  picked trace on a BVH tree of the reference mesh's own data. Building it is the slow part: about 114 ms for a
  made-up ball of 146,688 triangles, and seconds for a sculpt of millions.
  - Up to 1.2.175 one tree was kept. A groom script that traced each stroke on the full sculpt and then on a tie
    rebuilt the sculpt's tree on every stroke.
  - Now one large tree (over 65,536 triangles, `pick.REF_SMALL_TRIS`) is kept. Beside it the small ones stay: at most
    8 (`REF_SMALL_COUNT`) with 262,144 triangles together (`REF_SMALL_BUDGET`), the least recently used dropped first.
    So the most memory held is one large tree plus about 262,000 small triangles. A second large mesh replaces the
    large tree. The old tree is dropped before the new one is built, so two large trees never exist at once.
  - Nothing is simplified. Each tree is built from the mesh as it is, in its own space; the object's transform is read
    on every ray, so moving, hiding or disabling a reference builds nothing.
  - **No stale tree.** Two checks keep a tree true to its mesh:
    - On every ray the mesh's vertex, corner and face counts are compared, as before.
    - Once a stroke (`ops_draw.reference_projection`, which the viewport stroke and `S.reference_path` both call),
      `pick.reference_fresh` compares a hash of its positions and vertex normals. The normals follow the faces, so a
      turned edge with every count kept is seen too. This costs about 0.9 ms on that ball's 73,346 vertices.
    - So an edit, an undo, a change from Python (told to Blender with `mesh.update()` or not), a mesh swapped under
      the object, a deleted mesh and a new file each get a tree built from the mesh as it is now. Trees are keyed by
      the mesh's session id, not its name. The trees of deleted meshes go at the next stroke. Loading a file and
      turning the add-on off drop them all.
  - From code: `S.reference_trees()` lists the kept trees, least recently used first; `S.forget_references(mesh)`
    drops one (no argument: all) and says how many went. `pick.reference_bvh` and `pick.reference_span` are unchanged.
  - Measured in background Blender, one thread, on made-up meshes at the default limits: 12 strokes taking turns on a
    ball of 146,688 triangles and two rings of 384 triangles.
    - One tree at a time (as up to 1.2.175): 12 builds, 432 ms.
    - Now: 3 builds, 119 ms. A stroke of 5 rays on the kept ball took 1.8 ms, its check included.
    - Peak memory of that run 292 MB.
    - The same points every way, and the same as on a tree built for each stroke alone.
  - `tests/reference_cache.py`, on a ball head, a ball of 3,968 triangles and rings of 384, with the limits lowered so
    the ball counts as large:
    - The interleaved strokes: 12 builds one tree at a time against 3 kept, the same points, and the same as fresh trees.
    - The bounds: the oldest small tree goes past the triangle budget and past the count; a used tree moves to the end;
      a second large mesh replaces the first, never kept beside it.
    - Edits: positions moved, told to Blender or not; put back as an undo does; an edge turned on a bent ring with
      every count kept; a mesh swapped under the object and back; a deleted mesh; hidden, disabled and moved objects
      (no build; the points move with the object); `forget_references`, `clear_caches` and a new file.
    - Peak memory 182 MB.
  - **Limits.**
    - Two large meshes traced in turn still rebuild on each switch, as before; that is the memory bound.
    - A face change made from Python with every count, position and vertex normal unchanged (normals not recomputed,
      with no `mesh.update()`) is not seen. Call `S.forget_references(mesh)` after such a change.
    - Within a stroke each ray checks the counts only. A mesh changed in the middle of a stroke is seen at the next.
    - The trees made for an unevaluated tie, cap or proxy (`pick.nearest_on`, `ray_on`) are still keyed by name and
      counts. A same-count edit there can be missed until a file is loaded. The cap's own tree is keyed by its content.
    - Checked only in background Blender on made-up meshes, not in a window, on a real sculpt or with real undo.
- **Light Preview for Strand Layers** (1.2.177, HS Strand Layers version 4). A light viewport for a dense section,
  with the render unchanged.
  - The floor. The viewport shows round(Layer 2 × share) copies of each first-layer copy, and at least one. So
    it shows at least Layer 1 strands a guide, whatever the share.
    - Observed (1.2.174): a section of 857 guides, Layer 1 = 11 and Layer 2 = 4, renders 37,708 strands. At share
      0.1 the viewport showed 9,427 (25 %), not about 3,770, and share 0 showed the same.
    - Every Grow Hair evaluates new hair at least once in the viewport, and every count read in place (1.2.173)
      evaluates it again. Each paid that floor.
  - With Light Preview on, where round(Layer 2 × share) is 0, the viewport shows round(Layer 1 × Layer 2 × share)
    first-layer copies of each guide, with one copy each. It shows at least one a guide and at most Layer 1. Every
    guide keeps a strand.
    - That section shows 3,428 at share 0.1 and 857 at share 0.
    - Where round(Layer 2 × share) is 1 or more, the counts are those of Light Preview off.
    - Duplicate needs nothing like this: it already shows one strand a guide at share 0.
  - **Every strand it shows is one the render makes, at any share.** Each copy draws its noise by its place among
    all the copies the render makes, not by its place among those shown. In the render that place is the copy's
    own curve index, so the render is unchanged.
    - A strand shown at one share is still shown, unmoved, at every higher share.
    - Its `hs_streak` is the render's too.
    - With Light Preview off the viewport is as before. At shares where Light Preview shows as many strands as
      before, it shows other ones, all of them strands of the render.
    - Modifiers after Strand Layers that draw a random value for each strand by its number, such as Trim, Thin Tips,
      Frizz and the material's strand colours, number the strands as they arrive. In the viewport fewer arrive
      than in the render, as at any share below 1, with Light Preview on or off. So the strands Strand Layers makes
      are the render's, but their trim, frizz and colour in the viewport need not be.
  - **Off unless asked for.** Nothing in a file changes by itself.
    - Hair grown before 1.2.177 keeps the Strand Layers it was grown with (version 3 from 1.2.89), which has no
      Light Preview. The Settings panel says so in its Strand Layers box.
    - New hair gets version 4 with Light Preview off. In a file with an older groom the new group is "HS Strand
      Layers.001" (see "Older grooms keep their node groups").
    - With Light Preview off, version 4 is version 3, strand for strand, in the viewport and in the render.
  - **From code:**
    ```python
    hs.light_preview(hair_objects)                 # hair already grown: every input kept; {name: "on"}
    hs.light_preview(hair_objects, on=False)       # off again ("unchanged" on version 3 hair)
    hs.strand_layers(ob, ..., light=True)          # with the settings given; light=None keeps what it has
    hs.hair(..., layers={...}, light=True)         # new hair (a layers dict's own "light" wins)
    bpy.context.scene.hs_light_preview = True      # Grow Hair and the other buttons: new hair gets it
    ```
  - **By hand.** Hair Settings > Strand Layers > **Light Preview**, on hair grown with 1.2.177 or after. 1 Setup has
    **Light Preview for New Hair** under Viewport. It is off by default, and it changes no hair already grown.
    - Grow Hair makes a section's hair again, so a section grown again takes that scene setting. It does not take
      the one its old hair had.
    - The Viewport slider sets the share on light hair as on any other hair.
  - **`hs.light_preview(hair, on=True, force=False)` changes only the hair given.**
    - Hair on version 3 is moved to the current version 4 group first. Every input keeps its value, or its
      attribute and its name when it reads one, under the same identifier (Light Preview is a new one, Socket_14).
      So keyframes and drivers on an input still find it.
    - The version 3 group stays, under its own name, for the other hair that uses it. Blender leaves it out of a
      save once no hair uses it.
    - It is refused, and nothing changes on any of the hair given, when one of them:
      - is not curves, or is linked from another file;
      - has no Strand Layers, or more than one;
      - has a Strand Layers group that is linked, or older than version 3. `strand_layers()` moves those on, but
        with the settings you give it;
      - has a version 3 group that was edited. Its fingerprint (inputs, nodes, settings, values, links) differs
        from `LAYERS_V3_PRINT`, the group as 1.2.89 to 1.2.176 built it. `force=True` moves it anyway, and the
        edit is lost. A forced group whose inputs no longer match the current group's is still refused, after the
        current group has been made.
  - **Counting.**
    - `_shown_per_guide` rounds as the nodes do, in single precision. So `strand_counts` reads version 4 in place
      as it reads version 3 (`SHOWN_LAYERS_VERSIONS` = (3, 4)), with the stand-in's numbers.
    - Its entry for light hair has `"light": True`, and the table says "(Light Preview)".
    - `render_density`, `report(render_density=True)`, `bake` and `export_groom` evaluate at share 1, so they get
      every strand.
    - Under a `max_strands` guard, `render_density` can now go down to one strand a guide on light hair.
    - `game_budget` cuts Layer 1 and Layer 2 as before.
  - **Tested** in background Blender on made-up hair only (`tests/light_preview.py`; one lock, 11 guides, Layer 1 =
    11 and Layer 2 = 4 unless said otherwise). Everything below was read off the evaluated hair.
    - Version 4 with Light Preview off is version 3, point for point and `hs_streak` for `hs_streak`, at 16 shares
      from 0 to 1. With it on, at share 1 (the render's counts), it is version 3 too.
    - The version 3 the test builds has the fingerprint of the group 1.2.174 builds. That was checked once,
      against the add-on as committed.
    - With Light Preview on, at each of those shares:
      - every strand shown is one of the render's, with the render's `hs_streak`;
      - every guide keeps the same number;
      - the strands shown at a lower share are among those shown at a higher one.
    - Share 0.1 shows 4 a guide (11 off), share 0 shows 1 a guide.
    - The count is guides × `_shown_per_guide` for Layer 1 of 1 to 30, Layer 2 of 1 to 24 and 17 shares, on and
      off: 1,224 combinations.
    - `strand_counts` in place equals it on stand-ins, and no stand-in is made. `render_density` with and without
      a guard, `report(render_density=True)`, and a bake (and unbake) give the full count.
    - `light_preview` on one of three hair objects on one version 3 group (one of them in another collection) keeps
      every input of that one, an input read from an attribute, a driver and a keyframe. It renders the same. The
      other two keep their group, settings and evaluated strands exactly. The version 3 group keeps its name and
      fingerprint.
    - Each refusal above changes nothing, also in a list with hair it could change. `force` moves an edited group.
      The two linked cases were not tested.
    - A save and reload keeps both groups, the setting and the counts, and reuses the version 4 group.
    - `hair()`, `strand_layers()`, the scene setting and the Settings row work as described.
    - Also passed: `tests/group_reuse.py`, `tests/grow.py`, `tests/grow_speed.py`, `tests/panels.py`, and
      `tests/density.py` run function by function. The whole file at once went over the test machine's memory
      limit for one Blender.
    - Timing on a made-up section of 78 locks, 858 guides, Layer 1 = 11 and Layer 2 = 4, 16 points (one thread):
      - Light Preview off: share 0.1 shows 9,438 of 37,752 and evaluates in 570 ms. Share 0 shows the same.
      - Light Preview on: share 0.1 shows 3,432 in 201 ms, and share 0 shows 858 in 56 ms.
      - `strand_counts` in place: 971 ms off and 198 ms on.
  - **Not done.** Not tried by hand in a window, not on a real groom, not rendered. Nothing here draws a viewport.
- **Own Viewport Share for Grow Hair** (1.2.182). New hair can have its own viewport share from its first
  evaluation. Off by default.
  - What was wrong. Grow Hair made every new hair at the scene's Viewport share, and Blender evaluates it at that
    share before the operator returns. A share set afterwards with `hs.strand_layers(..., viewport=...)`, or a lower
    Layer 1 or 2, came too late: the first evaluation, and any material or `strand_counts` step before it, had been
    paid. A section of Layer 1 = 12 and Layer 2 = 24 shows 24 strands a guide at the default 0.1. At 0.018 it shows 5
    with Light Preview on, and 12 with it off.
  - **Don't move the scene's Viewport slider for this.** It writes its value to all the hair of the file, and all of it
    is evaluated again. Setting it back doesn't bring back the shares hair had of its own.
  - With the option on, Grow Hair makes the new hair, and its strays, with the share given. The scene's slider and
    all other hair stay as they are. It works for drawn sections, locks and shapes, buns with a Rope or Braid, live
    braids and scalp braids. The render gets every strand as before.
  - **From code:**
    ```python
    bpy.ops.hair_shapes.grow_hair(section="Bangs", ..., own_viewport=True, viewport=0.018)
    bpy.ops.hair_shapes.cover_hair(section="Bun", ..., own_viewport=True, viewport=0.018)
    ```
    - `viewport` does nothing without `own_viewport=True`. Neither is kept for the next use.
    - For the lowest count set `bpy.context.scene.hs_light_preview = True` first (it changes no hair already grown).
      Without it Strand Layers shows at least Layer 1 strands a guide, at any share.
    - A later `hs.strand_layers(ob, ...)` or `hs.strand_counts` works at the hair's share. Give `strand_layers` the same
      `viewport`: its own default is 0.1.
    - `hs.strays(..., viewport=0.1)` takes a share too.
  - **By hand.** 4 Grow Hair has **Own Viewport Share** and its share under the Grow Hair menu. Set them before you
    grow. The Grow Hair buttons of a selected shape and of a scalp braid use them too. The redo panel has them as well,
    but by then the hair has been evaluated once.
  - Afterwards it is hair like any other. The scene's Viewport slider sets its share with all the rest. A section
    grown again takes the option as it is set then, or the scene's share, not the share its old hair had. All sections
    gives the share only to the sections it grows. Turned off, strays keep the 0.1 they always had.
  - **Tested** in background Blender on made-up hair only (`tests/grow_share.py`). A depsgraph handler records each
    evaluation of each hair object. The whole file passes in one process (about a minute). Its parts also run alone
    (`-- sections`, `-- covered` and so on), which takes less memory.
    - The handler tells objects apart by `session_uid`, not by name: hair grown again has the name of the hair it
      replaces. Moving the scene's slider leaves an update waiting on all hair, so Blender can evaluate a section's old
      hair once more, at its old share, as Grow Hair starts. That is not the new hair's first evaluation. The test makes
      this happen on purpose. As a control it also sets the share only after the first evaluation, and catches it.
    - Off, the stacks, evaluated points and evaluations are those of the argument left out. Checked once against the
      add-on as committed at 1.2.177: 11 hair objects (a drawn section, locks, strays, a live braid, default and
      Layers settings), the same settings and points.
    - On, at 0.018 in a scene at 0.1: a drawn section (12 × 24), locks with Clumps and with Layers, and their strays.
      The first evaluation is at 0.018, and so is every other one. It makes guides × `_shown_per_guide` strands. At
      share 1 the points are those of the hair grown without the option, and `strand_counts` gives the same render count.
    - A roped bun and a live braid, through Grow Hair and through `cover_hair`; shares 0 and 1; Light Preview off.
    - The scene's share and all the older hair (settings and evaluated points) stay the same.
    - All sections leaves kept hair alone. A moved lock is followed at the own share. A material given by hand is kept
      when the section grows again. The scene's slider still sets all hair.
    - A waiting Build Meshes preview still stops Grow Hair, with nothing changed. After Confirm it grows, and its
      meshes are not built again.
    - The panel hands its setting to the buttons before the operator runs (read with a stand-in layout).
    - Cost: a drawn section of 193 guides, 12 × 24, 16 points, meshes already built, one thread. Grow Hair and its
      first evaluation made 4,632 strands in 0.87 s off, and 965 in 0.40 s on (with other tests running).
    - Also passed with this change, each whole: `tests/grow.py`, `panels.py`, `revise.py`, `root_taper.py`,
      `light_preview.py`, `strays_material.py`, `grow_speed.py`, `group_reuse.py`, `cover.py`, `braid.py` and
      `scalp_braid.py`. They grow with the option off.
  - **Not done.** Not tried by hand in a window, not on a real groom, not rendered. Scalp braids use the same code as the
    roped bun and were not tested with the option on. Convert Section, Strands from Hair Shapes and the other older
    buttons don't have the option, nor does the Grow Hair button of a shape in a section nested too deep for Grow
    Hair's menu (it runs Convert Section).
- **Where the method comes from:** the mesh-to-hair technique shared by Xeofrios (80 Level, 2023)
  and others. This script is Agent Orange's own build of it.

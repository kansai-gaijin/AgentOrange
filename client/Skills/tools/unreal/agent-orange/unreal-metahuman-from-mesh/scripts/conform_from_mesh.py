"""Unreal 5.8+: fit a new MetaHumanCharacter to a custom mesh, from a front portrait, as MetaHuman Creator's
From Custom Mesh does. Adapted from Epic's example_conform_from_custom_mesh.py (MetaHumanCharacter plugin).

Run it in the open editor (through execute_python: exec this file, then call conform(...)), or headless with
UnrealEditor.exe <project> -ExecutePythonScript=<a script that imports this and calls conform> -RenderOffscreen.
The commandlet (UnrealEditor-Cmd -run=pythonscript) conforms and saves, but every MetaHuman export asks for
Slate and crashes it, so don't export from there.

    import importlib.util, unreal
    spec = importlib.util.spec_from_file_location("mh", r"<skills_dir>/unreal-metahuman-from-mesh/scripts/conform_from_mesh.py")
    mh = importlib.util.module_from_spec(spec); spec.loader.exec_module(mh)
    result = mh.conform("/Game/Characters/SM_Hero_Head", r"D:/work/portrait.png", (0.0, 86.0, 147.7),
                        parts="head", character="/Game/Characters/MHC_Hero", export_fbx_dir=r"D:/work/out")

Returns a dict saying what happened. Raises with a reason when it can't go on.
"""
import unreal

# The solver's pipelines, from MetaHumanCharacter/Content/Body/IdentityTemplate/pipeline_presets.json.
# An empty name fails with "Failed to find pipeline".
PARTS = {
    "head": (unreal.TargetPartsType.HEAD_ONLY, "head_only"),
    "body": (unreal.TargetPartsType.BODY_ONLY, "body_only"),
    "combined": (unreal.TargetPartsType.COMBINED, "combined"),
}


def conform(mesh_path, portrait_path, camera_location, parts="combined", character="/Game/MetaHumans/MHC_Conformed",
            camera_yaw=-90.0, fov=40.0, export_fbx_dir=None):
    if parts not in PARTS:
        raise ValueError(f"parts is one of {sorted(PARTS)}")
    parts_type, pipeline = PARTS[parts]
    subsystem = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    said = {}

    # 1. The face's contours, from the portrait. Needs a clear, evenly lit, front-on face with its features.
    size, pixels = unreal.PromotedFrameUtils.get_promoted_frame_as_pixel_array_from_disk(portrait_path)
    if size.x <= 0 or size.y <= 0:
        raise RuntimeError(f"Couldn't read the portrait at {portrait_path}")
    tracked = subsystem.track_face_landmarks_from_image(pixels, size.x, size.y)
    if isinstance(tracked, tuple) and len(tracked) == 1:
        tracked = tracked[0]
    if not (tracked and hasattr(tracked, "items")):
        raise RuntimeError("No face found in the portrait: render it front-on, evenly lit, with the face's features showing.")
    said["face_curves"] = len(tracked)

    # 2. The mesh, as the solver reads it.
    mesh = unreal.load_asset(mesh_path)
    if mesh is None:
        raise RuntimeError(f"No mesh at {mesh_path}")
    vertices, indices, *_ = subsystem.get_mesh_data_for_conforming(mesh)
    said["mesh"] = {"vertices": len(vertices), "triangles": len(indices) // 3}

    # 3. A new character to fit.
    folder, name = character.rsplit("/", 1)
    if unreal.EditorAssetLibrary.does_asset_exist(character):
        raise RuntimeError(f"{character} exists already; give a new name, or delete it first.")
    asset = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        asset_name=name, package_path=folder, asset_class=unreal.MetaHumanCharacter,
        factory=unreal.new_object(type=unreal.MetaHumanCharacterFactoryNew))
    if asset is None or not subsystem.try_add_object_to_edit(asset):
        raise RuntimeError(f"Couldn't make or open {character} for editing; is it open in MetaHuman Creator?")

    done = False
    try:
        params = unreal.ConformTargetParams()
        params.conform_target_mesh.target_parts_type = parts_type
        if parts == "head":
            params.conform_target_mesh.head_vertices = vertices
            params.conform_target_mesh.head_vertex_indices = indices
        else:
            params.conform_target_mesh.body_vertices = vertices
            params.conform_target_mesh.body_vertex_indices = indices
            params.estimate_body_joints_from_mesh = True
        params.auto_solve = True
        params.body_conform_solve_settings.pipeline_name = pipeline

        view = unreal.MinimalViewInfo()
        view.location = unreal.Vector(*camera_location)
        view.rotation = unreal.Rotator(pitch=0.0, yaw=camera_yaw, roll=0.0)
        view.fov = fov
        view.aspect_ratio = float(size.x) / float(size.y)
        view.projection_mode = unreal.CameraProjectionMode.PERSPECTIVE
        params.curve_tracking_points = tracked
        params.camera_view_info = view
        params.image_size = size

        key = unreal.MetaHumanCharacterTargetMeshKey()
        if parts == "head":
            key.head_mesh = mesh
        elif parts == "body":
            key.body_mesh = mesh
        else:
            key.combined_mesh = mesh

        if not subsystem.conform_to_target_meshes(asset, key, params):
            raise RuntimeError("The conform failed; read LogMetaHumanCharacterEditor and Autorigger in the Output Log.")

        # The fitted pose, moved to MetaHuman's own A-pose, so the saved character is the standard one.
        subsystem.commit_posed_state_as_a_pose(asset, key)
        said["saved"] = unreal.EditorAssetLibrary.save_asset(character, only_if_is_dirty=False)

        if export_fbx_dir:
            export = unreal.MetaHumanGeometryExportParams()
            export.project_path = f"{folder}/{name}_Geometry"
            export.head_skeletal_mesh = True
            export.body_skeletal_mesh = parts != "head"
            export.overwrite_existing_assets = True
            unreal.MetaHumanCharacterExportBlueprintLibrary.export_geometry(asset, export)
            said["fbx"] = []
            for path in unreal.EditorAssetLibrary.list_assets(export.project_path, recursive=True):
                exported = unreal.load_asset(path)
                if isinstance(exported, unreal.SkeletalMesh):
                    task = unreal.AssetExportTask()
                    task.object = exported
                    task.filename = f"{export_fbx_dir.rstrip('/')}/{exported.get_name()}.fbx"
                    task.automated = True
                    task.prompt = False
                    task.replace_identical = True
                    if unreal.Exporter.run_asset_export_task(task):
                        said["fbx"].append(task.filename)
        done = True
        return said
    finally:
        if subsystem.is_object_added_for_editing(asset):
            subsystem.remove_object_to_edit(asset)
        if not done:
            unreal.EditorAssetLibrary.delete_asset(character)

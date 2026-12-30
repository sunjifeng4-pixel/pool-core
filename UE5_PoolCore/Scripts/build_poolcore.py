import os
import sys
import unreal

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
import build_water_system
import build_env_system
import build_player_features

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_TEX = os.path.join(PROJECT_ROOT, "RawAssets", "Textures")
RAW_MESH = os.path.join(PROJECT_ROOT, "RawAssets", "Meshes")

TEX_PATH = "/Game/PoolCore/Textures"
MESH_PATH = "/Game/PoolCore/Meshes"
MAT_PATH = "/Game/PoolCore/Materials"
MAP_PATH = "/Game/PoolCore/Maps/Lvl_PoolCore"

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
mat_lib = unreal.MaterialEditingLibrary
editor_lib = unreal.EditorAssetLibrary
actor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
level_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def log(msg):
    unreal.log(f"[PoolCore] {msg}")


def ensure_dir(content_path):
    if not editor_lib.does_directory_exist(content_path):
        editor_lib.make_directory(content_path)


def import_file(file_path, dest_path, asset_name=None, options=None):
    task = unreal.AssetImportTask()
    task.filename = file_path
    task.destination_path = dest_path
    if asset_name:
        task.destination_name = asset_name
    task.automated = True
    task.replace_existing = True
    task.save = True
    if options:
        task.options = options
    asset_tools.import_asset_tasks([task])
    imported = list(task.imported_object_paths)
    if imported:
        return editor_lib.load_asset(imported[0])
    target_name = asset_name or os.path.splitext(os.path.basename(file_path))[0]
    return editor_lib.load_asset(f"{dest_path}/{target_name}")


def import_textures():
    ensure_dir(TEX_PATH)
    loaded = {}
    for fname in sorted(os.listdir(RAW_TEX)):
        if not fname.lower().endswith(".png"):
            continue
        name = os.path.splitext(fname)[0]
        tex = import_file(os.path.join(RAW_TEX, fname), TEX_PATH, name)
        if isinstance(tex, unreal.Texture2D):
            if name.endswith("_Normal") or "WaterNormal" in name:
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
                tex.set_editor_property("srgb", False)
            elif name.endswith("_ORM"):
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
                tex.set_editor_property("srgb", False)
            elif "Caustics" in name:
                tex.set_editor_property("srgb", False)
            else:
                tex.set_editor_property("srgb", True)
            editor_lib.save_loaded_asset(tex)
            loaded[name] = tex
            log(f"Texture ready: {name}")
    return loaded


def import_meshes():
    ensure_dir(MESH_PATH)
    loaded = {}
    for fname in sorted(os.listdir(RAW_MESH)):
        if not fname.lower().endswith(".obj"):
            continue
        name = os.path.splitext(fname)[0]
        opts = unreal.FbxImportUI()
        try:
            opts.import_mesh = True
            opts.import_materials = False
            opts.import_textures = False
            opts.import_as_skeletal = False
            opts.static_mesh_import_data.combine_meshes = True
            opts.static_mesh_import_data.generate_lightmap_u_vs = False
            opts.static_mesh_import_data.auto_generate_collision = False
        except Exception:
            opts = None

        asset = import_file(os.path.join(RAW_MESH, fname), MESH_PATH, name, opts)
        if not isinstance(asset, unreal.StaticMesh):
            found = editor_lib.list_assets(f"{MESH_PATH}", recursive=True)
            for p in found:
                if name in p:
                    cand = editor_lib.load_asset(p)
                    if isinstance(cand, unreal.StaticMesh):
                        asset = cand
                        break
        if isinstance(asset, unreal.StaticMesh):
            try:
                bs = asset.get_editor_property("body_setup")
                if bs:
                    bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
            except Exception as e:
                log(f"Collision setup warning on {name}: {e}")
            try:
                ns = asset.get_editor_property("nanite_settings")
                if ns:
                    ns.enabled = False
                    asset.set_editor_property("nanite_settings", ns)
            except Exception:
                pass
            editor_lib.save_loaded_asset(asset)
            loaded[name] = asset
            try:
                smats = asset.get_editor_property("static_materials")
                if smats and len(smats) > 1:
                    snames = [str(sm.get_editor_property("material_slot_name")) for sm in smats]
                    log(f"Mesh ready: {name} (slots={snames})")
                else:
                    log(f"Mesh ready: {name}")
            except Exception:
                log(f"Mesh ready: {name}")
        else:
            log(f"WARNING: Failed to import mesh {name}")
    return loaded


def new_material(name):
    ensure_dir(MAT_PATH)
    full = f"{MAT_PATH}/{name}"
    if editor_lib.does_asset_exist(full):
        if not editor_lib.delete_asset(full):
            existing = editor_lib.load_asset(full)
            if existing is not None:
                mat_lib.delete_all_material_expressions(existing)
                return existing
    factory = unreal.MaterialFactoryNew()
    return asset_tools.create_asset(name, MAT_PATH, unreal.Material, factory)


def expr(mat, cls, x, y):
    return mat_lib.create_material_expression(mat, cls, x, y)


def make_const(mat, val, x, y):
    n = expr(mat, unreal.MaterialExpressionConstant, x, y)
    n.set_editor_property("r", float(val))
    return n


def make_vec3(mat, r, g, b, x, y):
    n = expr(mat, unreal.MaterialExpressionConstant3Vector, x, y)
    n.set_editor_property("constant", unreal.LinearColor(r, g, b, 1.0))
    return n


def make_tex(mat, tex, x, y, sampler_type=None):
    n = expr(mat, unreal.MaterialExpressionTextureSample, x, y)
    n.set_editor_property("texture", tex)
    if sampler_type is not None:
        try:
            n.set_editor_property("sampler_type", sampler_type)
        except Exception:
            pass
    return n


def make_world_triplanar_uv(mat, scale_cm, x, y):
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, x - 240, y - 40)
    wn = expr(mat, unreal.MaterialExpressionVertexNormalWS, x - 240, y + 60)
    custom = expr(mat, unreal.MaterialExpressionCustom, x, y)
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    custom.set_editor_property("description", f"TriplanarUV_{int(scale_cm)}")
    inputs = []
    for n in ("WorldPos", "WorldNormal"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", unreal.Name(n))
        inputs.append(ci)
    custom.set_editor_property("inputs", inputs)
    inv_s = 1.0 / float(scale_cm)
    custom.set_editor_property("code", f"""
float3 an = abs(WorldNormal);
float2 uv = (an.z + 0.001 >= an.x && an.z + 0.001 >= an.y) ? WorldPos.xy :
            ((an.x >= an.y) ? WorldPos.yz : WorldPos.xz);
return uv * {inv_s:.8f};
""")
    mat_lib.connect_material_expressions(wp, "", custom, "WorldPos")
    mat_lib.connect_material_expressions(wn, "", custom, "WorldNormal")
    return custom


def _build_porcelain_material(name, tex, mpc=None, use_world_uv=True):
    m = new_material(name)
    try:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_CLEAR_COAT)
    except Exception:
        pass
    bc = make_tex(m, tex["T_Porcelain_BaseColor"], -720, -240)
    nm = make_tex(m, tex["T_Porcelain_Normal"], -720, 60, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    orm = make_tex(m, tex["T_Porcelain_ORM"], -720, 320, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    if use_world_uv:
        uv_node = make_world_triplanar_uv(m, 160.0, -980, 60)
        mat_lib.connect_material_expressions(uv_node, "", bc, "UVs")
        mat_lib.connect_material_expressions(uv_node, "", nm, "UVs")
        mat_lib.connect_material_expressions(uv_node, "", orm, "UVs")

    # Gentle waterline wetness band around Z=42cm (darker & glossier near water)
    wp = expr(m, unreal.MaterialExpressionWorldPosition, -960, -480)
    mask_z = expr(m, unreal.MaterialExpressionComponentMask, -760, -480)
    mask_z.set_editor_property("r", False)
    mask_z.set_editor_property("g", False)
    mask_z.set_editor_property("b", True)
    mat_lib.connect_material_expressions(wp, "", mask_z, "")

    sub_z = expr(m, unreal.MaterialExpressionSubtract, -580, -480)
    sub_z.set_editor_property("const_b", 42.0)
    mat_lib.connect_material_expressions(mask_z, "", sub_z, "A")

    div_z = expr(m, unreal.MaterialExpressionDivide, -440, -480)
    div_z.set_editor_property("const_b", 28.0)
    mat_lib.connect_material_expressions(sub_z, "", div_z, "A")

    wet_clamp = expr(m, unreal.MaterialExpressionClamp, -300, -480)
    mat_lib.connect_material_expressions(div_z, "", wet_clamp, "")

    wet_tint = expr(m, unreal.MaterialExpressionLinearInterpolate, -140, -260)
    wet_tint.set_editor_property("const_a", 0.76)
    wet_tint.set_editor_property("const_b", 1.0)
    mat_lib.connect_material_expressions(wet_clamp, "", wet_tint, "Alpha")

    # Smooth tunnel interior darkness absorption (strictly inside Room 3 barrel tunnel & dark turnaround)
    t_dark = expr(m, unreal.MaterialExpressionCustom, -300, -640)
    t_dark.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    t_dark.set_editor_property("description", "TunnelDepthDarken")
    ci_twp = unreal.CustomInput()
    ci_twp.set_editor_property("input_name", unreal.Name("WorldPos"))
    t_dark.set_editor_property("inputs", [ci_twp])
    t_dark.set_editor_property("code", """float in1F = step(WorldPos.z, 390.0);
float zA = smoothstep(1352.0, 1580.0, WorldPos.x) * step(WorldPos.y, 360.0) * step(-360.0, WorldPos.y);
float zB = smoothstep(2125.0, 2245.0, WorldPos.x) * step(WorldPos.y, 1310.0) * step(-360.0, WorldPos.y);
return pow(saturate(max(zA, zB)), 0.75) * in1F;""")
    mat_lib.connect_material_expressions(wp, "", t_dark, "WorldPos")

    td_bc_lerp = expr(m, unreal.MaterialExpressionLinearInterpolate, -140, -560)
    td_bc_lerp.set_editor_property("const_a", 1.0)
    td_bc_lerp.set_editor_property("const_b", 0.035)
    mat_lib.connect_material_expressions(t_dark, "", td_bc_lerp, "Alpha")

    bc_mul = expr(m, unreal.MaterialExpressionMultiply, -10, -220)
    mat_lib.connect_material_expressions(bc, "RGB", bc_mul, "A")
    mat_lib.connect_material_expressions(wet_tint, "", bc_mul, "B")
    bc_dark = expr(m, unreal.MaterialExpressionMultiply, 140, -220)
    mat_lib.connect_material_expressions(bc_mul, "", bc_dark, "A")
    mat_lib.connect_material_expressions(td_bc_lerp, "", bc_dark, "B")
    mat_lib.connect_material_property(bc_dark, "", unreal.MaterialProperty.MP_BASE_COLOR)

    td_spec = expr(m, unreal.MaterialExpressionLinearInterpolate, -140, -390)
    td_spec.set_editor_property("const_a", 0.50)
    td_spec.set_editor_property("const_b", 0.05)
    mat_lib.connect_material_expressions(t_dark, "", td_spec, "Alpha")
    mat_lib.connect_material_property(td_spec, "", unreal.MaterialProperty.MP_SPECULAR)

    rough_lerp = expr(m, unreal.MaterialExpressionLinearInterpolate, -160, 260)
    rough_lerp.set_editor_property("const_a", 0.06)
    mat_lib.connect_material_expressions(orm, "G", rough_lerp, "B")
    mat_lib.connect_material_expressions(wet_clamp, "", rough_lerp, "Alpha")
    mat_lib.connect_material_property(rough_lerp, "", unreal.MaterialProperty.MP_ROUGHNESS)

    mat_lib.connect_material_property(nm, "RGB", unreal.MaterialProperty.MP_NORMAL)
    td_ao_lerp = expr(m, unreal.MaterialExpressionLinearInterpolate, -140, 120)
    td_ao_lerp.set_editor_property("const_a", 1.0)
    td_ao_lerp.set_editor_property("const_b", 0.08)
    mat_lib.connect_material_expressions(t_dark, "", td_ao_lerp, "Alpha")
    ao_dark = expr(m, unreal.MaterialExpressionMultiply, 40, 120)
    mat_lib.connect_material_expressions(orm, "R", ao_dark, "A")
    mat_lib.connect_material_expressions(td_ao_lerp, "", ao_dark, "B")
    mat_lib.connect_material_property(ao_dark, "", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)

    # Underwater animated optical caustics (sun-lit rooms fade out naturally during overcast/rain/night)
    if mpc is not None:
        c_time = expr(m, unreal.MaterialExpressionTime, -520, 680)
        c_sun = make_mpc_param(m, mpc, "OceanEmissiveScale", -520, 760)
        c_rain = make_mpc_param(m, mpc, "RainIntensity", -520, 840)
        c_ccov = make_mpc_param(m, mpc, "CloudCoverage", -520, 920)
        c_tint = make_mpc_param(m, mpc, "OceanTint", -520, 1000)
        c_node = expr(m, unreal.MaterialExpressionCustom, -180, 780)
        c_node.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
        c_node.set_editor_property("description", "PoolCoreUnderwaterCaustics")
        c_ins = []
        for nm_in in ("WorldPos", "Time", "SunScale", "RainInt", "CloudCov", "OceanTint", "TunnelDark"):
            ci_c = unreal.CustomInput()
            ci_c.set_editor_property("input_name", unreal.Name(nm_in))
            c_ins.append(ci_c)
        c_node.set_editor_property("inputs", c_ins)
        c_node.set_editor_property("code", """
float in1F = smoothstep(42.0, 34.0, WorldPos.z) * step(-90.0, WorldPos.z);
float inSkyXY = step(-520.0, WorldPos.x) * step(WorldPos.x, 660.0) * step(-1700.0, WorldPos.y) * step(WorldPos.y, -520.0);
float in2F = smoothstep(554.0, 544.0, WorldPos.z) * step(468.0, WorldPos.z) * inSkyXY;
float wetMask = saturate(max(in1F, in2F)) * (1.0 - TunnelDark);
float weatherFade = saturate(1.0 - RainInt * 0.72 - CloudCov * 0.48);
float dayBoost = saturate(SunScale * 1.15);
float mask = wetMask * weatherFade * dayBoost;
if (mask < 0.005) return float3(0.0, 0.0, 0.0);
float2 uvA = WorldPos.xy * 0.0175 + float2(Time * 0.09, -Time * 0.06);
float2 uvB = WorldPos.xy * 0.0245 + float2(-Time * 0.07, Time * 0.11);
float w1 = sin(uvA.x * 6.283 + sin(uvA.y * 5.1 + Time * 0.85)) * cos(uvA.y * 6.283 + cos(uvA.x * 4.7 - Time * 0.70));
float w2 = sin(uvB.x * 6.283 + cos(uvB.y * 5.7 - Time * 0.92)) * cos(uvB.y * 6.283 + sin(uvB.x * 4.3 + Time * 0.63));
float net = pow(saturate(1.0 - abs(w1 * 0.55 + w2 * 0.45)), 5.0);
float skyBoost = lerp(1.0, 2.2, in2F);
return float3(0.18, 0.36, 0.38) * OceanTint.rgb * net * mask * 0.52 * skyBoost;""")
        mat_lib.connect_material_expressions(wp, "", c_node, "WorldPos")
        mat_lib.connect_material_expressions(c_time, "", c_node, "Time")
        mat_lib.connect_material_expressions(c_sun, "", c_node, "SunScale")
        mat_lib.connect_material_expressions(c_rain, "", c_node, "RainInt")
        mat_lib.connect_material_expressions(c_ccov, "", c_node, "CloudCov")
        mat_lib.connect_material_expressions(c_tint, "", c_node, "OceanTint")
        mat_lib.connect_material_expressions(t_dark, "", c_node, "TunnelDark")
        mat_lib.connect_material_property(c_node, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    try:
        cc_prop = getattr(unreal.MaterialProperty, "MP_CUSTOM_DATA0", getattr(unreal.MaterialProperty, "MP_CUSTOM_DATA_0", None))
        ccr_prop = getattr(unreal.MaterialProperty, "MP_CUSTOM_DATA1", getattr(unreal.MaterialProperty, "MP_CUSTOM_DATA_1", None))
        if cc_prop is not None:
            td_cc = expr(m, unreal.MaterialExpressionLinearInterpolate, -160, 460)
            td_cc.set_editor_property("const_a", 0.28)
            td_cc.set_editor_property("const_b", 0.02)
            mat_lib.connect_material_expressions(t_dark, "", td_cc, "Alpha")
            mat_lib.connect_material_property(td_cc, "", cc_prop)
        if ccr_prop is not None:
            mat_lib.connect_material_property(make_const(m, 0.16, -160, 540), "", ccr_prop)
    except Exception as e:
        log(f"ClearCoat pin note: {e}")
    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    return m


def _build_plaster_material(name, tex, mpc=None, use_world_uv=True):
    m = new_material(name)
    bc = make_tex(m, tex["T_Plaster_BaseColor"], -720, -240)
    nm = make_tex(m, tex["T_Plaster_Normal"], -720, 60, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    orm = make_tex(m, tex["T_Plaster_ORM"], -720, 320, unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    if use_world_uv:
        uv_node = make_world_triplanar_uv(m, 180.0, -980, 60)
        mat_lib.connect_material_expressions(uv_node, "", bc, "UVs")
        mat_lib.connect_material_expressions(uv_node, "", nm, "UVs")
        mat_lib.connect_material_expressions(uv_node, "", orm, "UVs")
    mat_lib.connect_material_property(bc, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mat_lib.connect_material_property(nm, "RGB", unreal.MaterialProperty.MP_NORMAL)
    mat_lib.connect_material_property(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    mat_lib.connect_material_property(orm, "G", unreal.MaterialProperty.MP_ROUGHNESS)
    if mpc is not None:
        wp = expr(m, unreal.MaterialExpressionWorldPosition, -720, 540)
        c_time = expr(m, unreal.MaterialExpressionTime, -720, 620)
        c_sun = make_mpc_param(m, mpc, "OceanEmissiveScale", -720, 700)
        c_rain = make_mpc_param(m, mpc, "RainIntensity", -720, 780)
        c_ccov = make_mpc_param(m, mpc, "CloudCoverage", -720, 860)
        c_tint = make_mpc_param(m, mpc, "OceanTint", -720, 940)
        c_node = expr(m, unreal.MaterialExpressionCustom, -220, 700)
        c_node.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
        c_node.set_editor_property("description", "PoolCoreUnderwaterCaustics")
        c_ins = []
        for nm_in in ("WorldPos", "Time", "SunScale", "RainInt", "CloudCov", "OceanTint"):
            ci_c = unreal.CustomInput()
            ci_c.set_editor_property("input_name", unreal.Name(nm_in))
            c_ins.append(ci_c)
        c_node.set_editor_property("inputs", c_ins)
        c_node.set_editor_property("code", """
float wetMask = smoothstep(42.0, 34.0, WorldPos.z) * step(-90.0, WorldPos.z);
float weatherFade = saturate(1.0 - RainInt * 0.72 - CloudCov * 0.48);
float mask = wetMask * weatherFade * saturate(SunScale * 1.15);
if (mask < 0.005) return float3(0.0, 0.0, 0.0);
float2 uvA = WorldPos.xy * 0.0175 + float2(Time * 0.09, -Time * 0.06);
float2 uvB = WorldPos.xy * 0.0245 + float2(-Time * 0.07, Time * 0.11);
float w1 = sin(uvA.x * 6.283 + sin(uvA.y * 5.1 + Time * 0.85)) * cos(uvA.y * 6.283 + cos(uvA.x * 4.7 - Time * 0.70));
float w2 = sin(uvB.x * 6.283 + cos(uvB.y * 5.7 - Time * 0.92)) * cos(uvB.y * 6.283 + sin(uvB.x * 4.3 + Time * 0.63));
float net = pow(saturate(1.0 - abs(w1 * 0.55 + w2 * 0.45)), 5.0);
return float3(0.18, 0.34, 0.36) * OceanTint.rgb * net * mask * 0.45;""")
        mat_lib.connect_material_expressions(wp, "", c_node, "WorldPos")
        mat_lib.connect_material_expressions(c_time, "", c_node, "Time")
        mat_lib.connect_material_expressions(c_sun, "", c_node, "SunScale")
        mat_lib.connect_material_expressions(c_rain, "", c_node, "RainInt")
        mat_lib.connect_material_expressions(c_ccov, "", c_node, "CloudCov")
        mat_lib.connect_material_expressions(c_tint, "", c_node, "OceanTint")
        mat_lib.connect_material_property(c_node, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    return m


def make_mpc_param(m, mpc, name, x, y):
    cp = expr(m, unreal.MaterialExpressionCollectionParameter, x, y)
    cp.set_editor_property("collection", mpc)
    cp.set_editor_property("parameter_name", unreal.Name(name))
    return cp


def create_materials(tex, mpc=None):
    mats = {}

    # 1. Warm Ivory-Cream Porcelain (world triplanar for boxes, mesh UV for curved/cylindrical meshes)
    mats["porcelain_world"] = _build_porcelain_material("M_PorcelainTile_World", tex, mpc=mpc, use_world_uv=True)
    mats["porcelain_mesh"] = _build_porcelain_material("M_PorcelainTile_Mesh", tex, mpc=mpc, use_world_uv=False)

    # 2. Smooth Matte Warm Plaster (Room 5)
    mats["plaster_world"] = _build_plaster_material("M_WarmPlaster", tex, mpc=mpc, use_world_uv=True)
    mats["plaster_mesh"] = _build_plaster_material("M_WarmPlaster_Mesh", tex, mpc=mpc, use_world_uv=False)

    # 3. SingleLayerWater Optical Refracting Jade-Emerald / Turquoise Pool Water
    m = new_material("M_PoolWater")
    try:
        m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
        m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_OPAQUE)
    except Exception as e:
        log(f"SingleLayerWater property note: {e}")

    wp_w = expr(m, unreal.MaterialExpressionWorldPosition, -1120, -120)
    wp_xy = expr(m, unreal.MaterialExpressionComponentMask, -980, -120)
    wp_xy.set_editor_property("r", True)
    wp_xy.set_editor_property("g", True)
    wp_xy.set_editor_property("b", False)
    mat_lib.connect_material_expressions(wp_w, "", wp_xy, "")

    uv_scale_a = expr(m, unreal.MaterialExpressionMultiply, -860, -160)
    uv_scale_a.set_editor_property("const_b", 0.0026)
    mat_lib.connect_material_expressions(wp_xy, "", uv_scale_a, "A")
    pan_a = expr(m, unreal.MaterialExpressionPanner, -700, -160)
    pan_a.set_editor_property("speed_x", 0.014)
    pan_a.set_editor_property("speed_y", 0.009)
    mat_lib.connect_material_expressions(uv_scale_a, "", pan_a, "Coordinate")

    uv_scale_b = expr(m, unreal.MaterialExpressionMultiply, -860, 120)
    uv_scale_b.set_editor_property("const_b", 0.0040)
    mat_lib.connect_material_expressions(wp_xy, "", uv_scale_b, "A")
    pan_b = expr(m, unreal.MaterialExpressionPanner, -700, 120)
    pan_b.set_editor_property("speed_x", -0.011)
    pan_b.set_editor_property("speed_y", 0.016)
    mat_lib.connect_material_expressions(uv_scale_b, "", pan_b, "Coordinate")

    na = make_tex(m, tex["T_WaterNormal_A"], -500, -160, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    nb = make_tex(m, tex["T_WaterNormal_B"], -500, 120, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mat_lib.connect_material_expressions(pan_a, "", na, "UVs")
    mat_lib.connect_material_expressions(pan_b, "", nb, "UVs")

    # Pure glass-still calm normal at rest; NormA/NormB are blended ONLY when ripples are active!
    n_base = make_vec3(m, 0.0, 0.0, 1.0, -140, -20)

    def make_scalar_param(name, default_val, x, y):
        sp = expr(m, unreal.MaterialExpressionScalarParameter, x, y)
        sp.set_editor_property("parameter_name", unreal.Name(name))
        sp.set_editor_property("default_value", float(default_val))
        return sp

    def make_vector_param(name, rgba, x, y):
        vp = expr(m, unreal.MaterialExpressionVectorParameter, x, y)
        vp.set_editor_property("parameter_name", unreal.Name(name))
        vp.set_editor_property("default_value", unreal.LinearColor(*rgba))
        return vp

    p_time = make_scalar_param("SimTime", 0.0, -1040, 380)
    p_sub = make_scalar_param("SubmersionAlpha", 0.0, -1040, 470)
    p_ppos = make_vector_param("PlayerPos", (0.0, 0.0, -500.0, 0.0), -1040, 560)
    p_pvel = make_vector_param("PlayerVel", (0.0, 0.0, 0.0, 0.0), -1040, 680)
    p_ripples = [make_vector_param(f"Ripple{i}", (0.0, 0.0, -99.0, 0.0), -1040, 800 + i * 110) for i in range(10)]
    p_rain = make_mpc_param(m, mpc, "RainIntensity", -1040, 2000)

    custom = expr(m, unreal.MaterialExpressionCustom, -580, 540)
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT4)
    custom.set_editor_property("description", "PoolCoreInteractiveRipplesV2")
    in_names = ["WorldPos", "SimTime", "SubmersionAlpha", "PlayerPos", "PlayerVel"] + [f"Ripple{i}" for i in range(10)] + ["NormA", "NormB", "RainIntensity"]
    c_inputs = []
    for in_name in in_names:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", unreal.Name(in_name))
        c_inputs.append(ci)
    custom.set_editor_property("inputs", c_inputs)

    hlsl = """
float2 p = WorldPos.xy;
float2 grad = float2(0.0, 0.0);
float foam = 0.0;
float _keepSub = SubmersionAlpha * 0.0;

// 5 physically separated water basins:
// 0 = 1F Connected Hall Network (R1 + R2 + R3 + Dark Turn)
// 1 = 1F Room 4 Skylight Pool
// 2 = 1F Room 5 Sunken Plaster Pool
// 3 = 2F Room 6 Open SkyPool
// 4 = 1F Room 7 Echo Dome Rotunda
int pxBasin = (WorldPos.z > 250.0) ? 3 :
              ((WorldPos.x < -900.0 && WorldPos.y > 700.0) ? 4 :
              ((WorldPos.x < -970.0) ? 2 :
              ((WorldPos.y > 890.0 && (WorldPos.x < 2075.0 || WorldPos.y > 1350.0)) ? 1 : 0)));

// Basin 0 solid walls (R1<->R2 piers, R1<->R3 piers, R3 tunnel/turn corner, R1_ArchS & R1_ArchW piers)
float4 b0[9] = {
    float4(-720.0, -845.0, -115.0, -685.0),
    float4( 115.0, -845.0,  720.0, -685.0),
    float4( 680.0, -720.0,  720.0, -105.0),
    float4( 680.0,  105.0,  720.0,  720.0),
    float4(1350.0,  260.0, 2220.0,  915.0),
    float4(-720.0,  680.0, -105.0,  720.0),
    float4( 105.0,  680.0,  720.0,  720.0),
    float4(-720.0, -720.0, -680.0, -105.0),
    float4(-720.0,  105.0, -680.0,  720.0)
};
// Basin 1 solid dry peninsula (R4_Peninsula + R4_EastLand)
float4 b1 = float4(520.0, 1200.0, 2100.0, 1420.0);

int plBasin = (PlayerPos.b > 250.0) ? 3 :
              ((PlayerPos.x < -900.0 && PlayerPos.y > 700.0) ? 4 :
              ((PlayerPos.x < -970.0) ? 2 :
              ((PlayerPos.y > 890.0 && (PlayerPos.x < 2075.0 || PlayerPos.y > 1350.0)) ? 1 : 0)));

// Sustained walking bow wave & Kelvin V-wake ONLY (PlayerPos.a is smoothed WakeAlpha; PlayerVel.xy is smoothed direction)
// Removed non-physical global concentric field (mvEnv) that popped room-wide on short key taps.
if ((pxBasin == plBasin) && abs(WorldPos.z - PlayerPos.b) < 20.0 && PlayerPos.a > 0.02)
{
    float wakeAlpha = smoothstep(0.12, 0.78, PlayerPos.a);
    if (wakeAlpha > 0.001)
    {
        float2 wakeGrad = float2(0.0, 0.0);
        float wakeFoam = 0.0;
        float2 d = p - PlayerPos.xy;
        float2 vel = PlayerVel.xy;
        float vLen = length(vel);
        float2 fwd = (vLen > 0.001) ? (vel / vLen) : float2(1.0, 0.0);
        float2 right = float2(-fwd.y, fwd.x);
        float ahead = dot(d, fwd);
        float side = abs(dot(d, right));

        // Soft local bow wave ahead of legs (builds smoothly during sustained walking, glides out on stop)
        float bowCenter = 44.0;
        float bowDist = abs(ahead - bowCenter);
        float bowLat = exp(-(side * side) / 2200.0);
        float bowEnv = exp(-(bowDist * bowDist) / 780.0) * bowLat * wakeAlpha;
        float bowSlope = -sin((ahead - bowCenter) * 0.14) * bowEnv * 1.15;
        wakeGrad += fwd * bowSlope;
        wakeFoam += bowEnv * 0.38;

        // Kelvin V-wake trailing behind player (reach grows smoothly with wakeAlpha so it never pops across meters)
        float maxTrail = 60.0 + 260.0 * wakeAlpha;
        if (ahead < 24.0 && ahead > -maxTrail)
        {
            float trailDist = 24.0 - ahead;
            float trailEndFade = smoothstep(maxTrail, maxTrail * 0.65, trailDist);
            float wakeHalfW = 20.0 + trailDist * 0.42;
            float edge = abs(side - wakeHalfW);
            float wakeBand = exp(-(edge * edge) / 520.0) * exp(-trailDist * 0.0078) * trailEndFade * wakeAlpha;
            float wakeDir = (dot(d, right) >= 0.0) ? 1.0 : -1.0;
            wakeGrad += right * (wakeDir * cos(edge * 0.22) * wakeBand * 1.05);
            wakeFoam += wakeBand * 0.36;
        }

        if (length(wakeGrad) + wakeFoam > 0.001)
        {
            float wOcc = 0.0;
            float wSegLen = length(d);
            if (wSegLen > 1.0)
            {
                float2 wSafeD = float2((abs(d.x) > 1e-4) ? d.x : 1e-4, (abs(d.y) > 1e-4) ? d.y : 1e-4);
                float2 wInvD = 1.0 / wSafeD;
                if (pxBasin == 1)
                {
                    float2 t0 = (b1.xy - PlayerPos.xy) * wInvD;
                    float2 t1 = (b1.zw - PlayerPos.xy) * wInvD;
                    float2 tMin = min(t0, t1);
                    float2 tMax = max(t0, t1);
                    float tEnter = max(max(tMin.x, tMin.y), 0.0);
                    float tExit = min(min(tMax.x, tMax.y), 1.0);
                    float hitLen = max(0.0, tExit - tEnter) * wSegLen;
                    wOcc = max(wOcc, smoothstep(0.0, 36.0, hitLen));
                }
                else if (pxBasin == 0)
                {
                    [unroll]
                    for (int bi = 0; bi < 9; bi++)
                    {
                        float4 ob = b0[bi];
                        float2 t0 = (ob.xy - PlayerPos.xy) * wInvD;
                        float2 t1 = (ob.zw - PlayerPos.xy) * wInvD;
                        float2 tMin = min(t0, t1);
                        float2 tMax = max(t0, t1);
                        float tEnter = max(max(tMin.x, tMin.y), 0.0);
                        float tExit = min(min(tMax.x, tMax.y), 1.0);
                        float hitLen = max(0.0, tExit - tEnter) * wSegLen;
                        wOcc = max(wOcc, smoothstep(0.0, 36.0, hitLen));
                    }
                }
            }
            grad += wakeGrad * (1.0 - wOcc);
            foam += wakeFoam * (1.0 - wOcc);
        }
    }
}

// True time-propagating expanding rings (10 slots: tap push-offs, footsteps, braking settles, entry/exit/landings)
// Starts cleanly at ankle radius (14 cm) and radiates outward across the basin, blocked by dry walkways & walls!
float4 ripples[10] = { Ripple0, Ripple1, Ripple2, Ripple3, Ripple4, Ripple5, Ripple6, Ripple7, Ripple8, Ripple9 };
[unroll]
for (int i = 0; i < 10; i++)
{
    float4 rp = ripples[i];
    float rpAmp = abs(rp.a);
    int rpBasin = (rp.a < 0.0) ? 3 :
                  ((rp.x < -900.0 && rp.y > 700.0) ? 4 :
                  ((rp.x < -970.0) ? 2 :
                  ((rp.y > 890.0 && (rp.x < 2075.0 || rp.y > 1350.0)) ? 1 : 0)));
    float age = SimTime - rp.b;
    if (rpAmp > 0.01 && (pxBasin == rpBasin) && age > 0.001 && age < 4.6)
    {
        float2 d = p - rp.xy;
        float dist = max(length(d), 0.001);
        float2 dir = d / dist;
        float radius = 14.0 + age * 118.0;
        float delta = dist - radius;
        float fadeIn = smoothstep(0.0, 0.10, age);
        float fadeOut = smoothstep(4.6, 3.4, age);
        float centerMask = smoothstep(0.0, 14.0, dist);
        float width = 900.0 + age * 460.0;
        float env = exp(-(delta * delta) / width) * exp(-age * 0.90) * fadeIn * fadeOut * centerMask * rpAmp;
        if (env > 0.002)
        {
            float rOcc = 0.0;
            if (dist > 1.0)
            {
                float2 rSafeD = float2((abs(d.x) > 1e-4) ? d.x : 1e-4, (abs(d.y) > 1e-4) ? d.y : 1e-4);
                float2 rInvD = 1.0 / rSafeD;
                if (pxBasin == 1)
                {
                    float2 t0 = (b1.xy - rp.xy) * rInvD;
                    float2 t1 = (b1.zw - rp.xy) * rInvD;
                    float2 tMin = min(t0, t1);
                    float2 tMax = max(t0, t1);
                    float tEnter = max(max(tMin.x, tMin.y), 0.0);
                    float tExit = min(min(tMax.x, tMax.y), 1.0);
                    float hitLen = max(0.0, tExit - tEnter) * dist;
                    rOcc = max(rOcc, smoothstep(0.0, 36.0, hitLen));
                }
                else if (pxBasin == 0)
                {
                    [unroll]
                    for (int bj = 0; bj < 9; bj++)
                    {
                        float4 ob = b0[bj];
                        float2 t0 = (ob.xy - rp.xy) * rInvD;
                        float2 t1 = (ob.zw - rp.xy) * rInvD;
                        float2 tMin = min(t0, t1);
                        float2 tMax = max(t0, t1);
                        float tEnter = max(max(tMin.x, tMin.y), 0.0);
                        float tExit = min(min(tMax.x, tMax.y), 1.0);
                        float hitLen = max(0.0, tExit - tEnter) * dist;
                        rOcc = max(rOcc, smoothstep(0.0, 36.0, hitLen));
                    }
                }
            }
            env *= (1.0 - rOcc);
            float waveD = cos(delta * 0.22) * env * 1.55;
            grad += dir * waveD;
            float crest = saturate(sin(delta * 0.22) * 0.5 + 0.5);
            foam += crest * env * 0.42;
        }
    }
}

// All 7 indoor pools (including Room 6 under R6_Roof and Room 2 under R2_Ceiling) are roof-covered;
// keep indoor water surfaces strictly dry from overhead rain while rain falls outside openings.
float _keepRain = RainIntensity * 0.0;

// Organic micro-ripple breakup strictly gated by active disturbance (exact 0 when still!)
float disturb = smoothstep(0.015, 0.28, length(grad) + foam);
grad += (NormA.xy + NormB.xy) * (0.20 * disturb);

return float4(grad.x + _keepSub + _keepRain, grad.y, 0.0, saturate(foam));
"""
    custom.set_editor_property("code", hlsl)
    mat_lib.connect_material_expressions(wp_w, "", custom, "WorldPos")
    mat_lib.connect_material_expressions(p_time, "", custom, "SimTime")
    mat_lib.connect_material_expressions(p_sub, "", custom, "SubmersionAlpha")
    mat_lib.connect_material_expressions(p_ppos, "RGBA", custom, "PlayerPos")
    mat_lib.connect_material_expressions(p_pvel, "RGBA", custom, "PlayerVel")
    for i, rp in enumerate(p_ripples):
        mat_lib.connect_material_expressions(rp, "RGBA", custom, f"Ripple{i}")
    mat_lib.connect_material_expressions(na, "RGB", custom, "NormA")
    mat_lib.connect_material_expressions(nb, "RGB", custom, "NormB")
    mat_lib.connect_material_expressions(p_rain, "", custom, "RainIntensity")

    rip_grad = expr(m, unreal.MaterialExpressionComponentMask, -340, 440)
    rip_grad.set_editor_property("r", True)
    rip_grad.set_editor_property("g", True)
    rip_grad.set_editor_property("b", True)
    rip_grad.set_editor_property("a", False)
    mat_lib.connect_material_expressions(custom, "", rip_grad, "")

    n_rip_add = expr(m, unreal.MaterialExpressionAdd, -20, 40)
    mat_lib.connect_material_expressions(n_base, "", n_rip_add, "A")
    mat_lib.connect_material_expressions(rip_grad, "", n_rip_add, "B")

    foam_mask = expr(m, unreal.MaterialExpressionComponentMask, -340, 620)
    foam_mask.set_editor_property("r", False)
    foam_mask.set_editor_property("g", False)
    foam_mask.set_editor_property("b", False)
    foam_mask.set_editor_property("a", True)
    mat_lib.connect_material_expressions(custom, "", foam_mask, "")

    # Depth-driven jade-turquoise turbidity veil (0.0 at shorelines -> softly veiled bottom tiles!)
    sd_nw = expr(m, unreal.MaterialExpressionSceneDepthWithoutWater, -920, 960)
    pix_d = expr(m, unreal.MaterialExpressionPixelDepth, -920, 1080)
    depth_sub = expr(m, unreal.MaterialExpressionSubtract, -740, 1010)
    mat_lib.connect_material_expressions(sd_nw, "", depth_sub, "A")
    mat_lib.connect_material_expressions(pix_d, "", depth_sub, "B")

    haze_custom = expr(m, unreal.MaterialExpressionCustom, -540, 1010)
    haze_custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    haze_custom.set_editor_property("description", "PoolWaterDepthHaze")
    ci_wd = unreal.CustomInput()
    ci_wd.set_editor_property("input_name", unreal.Name("WaterDepth"))
    ci_hwp = unreal.CustomInput()
    ci_hwp.set_editor_property("input_name", unreal.Name("WorldPos"))
    haze_custom.set_editor_property("inputs", [ci_wd, ci_hwp])
    haze_custom.set_editor_property("code", """float d = max(0.0, WaterDepth);
float haze = saturate(1.0 - exp(-d * 0.045));
float in1F = step(WorldPos.z, 250.0);
float inBarrel = smoothstep(1260.0, 1520.0, WorldPos.x) * step(WorldPos.y, 380.0);
float inTurn = smoothstep(2115.0, 2235.0, WorldPos.x) * step(WorldPos.y, 1320.0);
float inR3Deep = saturate(max(inBarrel, inTurn)) * in1F;
float inR3Hall = smoothstep(820.0, 1340.0, WorldPos.x) * step(WorldPos.y, 380.0) * in1F;
// Compensate for higher rooftop EV100 auto-exposure in Room 6 (Z=554)
float skyPoolBoost = lerp(1.0, 6.5, smoothstep(420.0, 490.0, WorldPos.z));
float roomLightMask = lerp(1.0, 0.25, inR3Hall) * lerp(1.0, 0.0, inR3Deep) * skyPoolBoost;
return float3(haze, haze * roomLightMask, 1.0 - inR3Deep);""")
    mat_lib.connect_material_expressions(depth_sub, "", haze_custom, "WaterDepth")
    mat_lib.connect_material_expressions(wp_w, "", haze_custom, "WorldPos")

    haze_r = expr(m, unreal.MaterialExpressionComponentMask, -360, 960)
    haze_r.set_editor_property("r", True)
    haze_r.set_editor_property("g", False)
    haze_r.set_editor_property("b", False)
    haze_r.set_editor_property("a", False)
    mat_lib.connect_material_expressions(haze_custom, "", haze_r, "")

    haze_em_g = expr(m, unreal.MaterialExpressionComponentMask, -360, 1060)
    haze_em_g.set_editor_property("r", False)
    haze_em_g.set_editor_property("g", True)
    haze_em_g.set_editor_property("b", False)
    haze_em_g.set_editor_property("a", False)
    mat_lib.connect_material_expressions(haze_custom, "", haze_em_g, "")

    haze_vis_b = expr(m, unreal.MaterialExpressionComponentMask, -360, 1160)
    haze_vis_b.set_editor_property("r", False)
    haze_vis_b.set_editor_property("g", False)
    haze_vis_b.set_editor_property("b", True)
    haze_vis_b.set_editor_property("a", False)
    mat_lib.connect_material_expressions(haze_custom, "", haze_vis_b, "")

    base_col_expr = expr(m, unreal.MaterialExpressionLinearInterpolate, -220, -340)
    mat_lib.connect_material_expressions(make_vec3(m, 0.20, 0.56, 0.56, -400, -400), "", base_col_expr, "A")
    mat_lib.connect_material_expressions(make_vec3(m, 0.86, 0.96, 0.97, -400, -280), "", base_col_expr, "B")
    mat_lib.connect_material_expressions(foam_mask, "", base_col_expr, "Alpha")
    bc_vis_scale = expr(m, unreal.MaterialExpressionLinearInterpolate, -120, -440)
    bc_vis_scale.set_editor_property("const_a", 0.10)
    bc_vis_scale.set_editor_property("const_b", 1.0)
    mat_lib.connect_material_expressions(haze_vis_b, "", bc_vis_scale, "Alpha")
    base_col_dark = expr(m, unreal.MaterialExpressionMultiply, -20, -340)
    mat_lib.connect_material_expressions(base_col_expr, "", base_col_dark, "A")
    mat_lib.connect_material_expressions(bc_vis_scale, "", base_col_dark, "B")
    rough_expr = expr(m, unreal.MaterialExpressionLinearInterpolate, -40, -180)
    rough_expr.set_editor_property("const_a", 0.018)
    rough_expr.set_editor_property("const_b", 0.22)
    mat_lib.connect_material_expressions(foam_mask, "", rough_expr, "Alpha")

    depth_em = expr(m, unreal.MaterialExpressionMultiply, -180, 820)
    mat_lib.connect_material_expressions(make_vec3(m, 0.032, 0.122, 0.112, -360, 880), "", depth_em, "A")
    mat_lib.connect_material_expressions(haze_em_g, "", depth_em, "B")
    foam_em = expr(m, unreal.MaterialExpressionMultiply, -180, 620)
    mat_lib.connect_material_expressions(make_vec3(m, 0.09, 0.17, 0.19, -360, 680), "", foam_em, "A")
    mat_lib.connect_material_expressions(foam_mask, "", foam_em, "B")
    foam_em_dark = expr(m, unreal.MaterialExpressionMultiply, -90, 620)
    mat_lib.connect_material_expressions(foam_em, "", foam_em_dark, "A")
    mat_lib.connect_material_expressions(haze_vis_b, "", foam_em_dark, "B")
    total_em = expr(m, unreal.MaterialExpressionAdd, -20, 700)
    mat_lib.connect_material_expressions(depth_em, "", total_em, "A")
    mat_lib.connect_material_expressions(foam_em_dark, "", total_em, "B")

    depth_op = expr(m, unreal.MaterialExpressionMultiply, -240, 220)
    depth_op.set_editor_property("const_b", 0.80)
    mat_lib.connect_material_expressions(haze_r, "", depth_op, "A")
    foam_op_raw = expr(m, unreal.MaterialExpressionMultiply, -240, 360)
    foam_op_raw.set_editor_property("const_b", 0.88)
    mat_lib.connect_material_expressions(foam_mask, "", foam_op_raw, "A")
    final_op = expr(m, unreal.MaterialExpressionMax, -60, 260)
    mat_lib.connect_material_expressions(depth_op, "", final_op, "A")
    mat_lib.connect_material_expressions(foam_op_raw, "", final_op, "B")

    water_spec = expr(m, unreal.MaterialExpressionLinearInterpolate, -240, -140)
    water_spec.set_editor_property("const_a", 0.18)
    water_spec.set_editor_property("const_b", 0.52)
    mat_lib.connect_material_expressions(haze_vis_b, "", water_spec, "Alpha")

    n_norm = expr(m, unreal.MaterialExpressionNormalize, 100, 20)
    mat_lib.connect_material_expressions(n_rip_add, "", n_norm, "")

    mat_lib.connect_material_property(base_col_dark, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mat_lib.connect_material_property(rough_expr, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat_lib.connect_material_property(total_em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat_lib.connect_material_property(water_spec, "", unreal.MaterialProperty.MP_SPECULAR)
    mat_lib.connect_material_property(n_norm, "", unreal.MaterialProperty.MP_NORMAL)
    mat_lib.connect_material_property(final_op, "", unreal.MaterialProperty.MP_OPACITY)

    try:
        slw = expr(m, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, 60, 280)
        scatt = make_vec3(m, 0.0014, 0.0072, 0.0078, -280, 280)
        absorb = make_vec3(m, 0.0150, 0.0014, 0.0012, -280, 420)
        mat_lib.connect_material_expressions(scatt, "", slw, "ScatteringCoefficients")
        mat_lib.connect_material_expressions(absorb, "", slw, "AbsorptionCoefficients")
        mat_lib.connect_material_expressions(make_const(m, 0.25, -280, 560), "", slw, "PhaseG")
        mat_lib.connect_material_expressions(make_vec3(m, 0.08, 0.15, 0.15, -280, 680), "", slw, "ColorScaleBehindWater")
    except Exception as e:
        log(f"SingleLayerWaterMaterialOutput fallback note: {e}")

    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    mats["water"] = m

    # 4. Zero-Tiling Dual-Octave Sunlit 3D Cloud Sea (Room 6 exterior)
    m = new_material("M_CloudSea")
    wp_c = expr(m, unreal.MaterialExpressionWorldPosition, -1120, 0)
    c_xy = expr(m, unreal.MaterialExpressionComponentMask, -960, -80)
    c_xy.set_editor_property("r", True)
    c_xy.set_editor_property("g", True)
    c_xy.set_editor_property("b", False)
    mat_lib.connect_material_expressions(wp_c, "", c_xy, "")
    c_z = expr(m, unreal.MaterialExpressionComponentMask, -960, 220)
    c_z.set_editor_property("r", False)
    c_z.set_editor_property("g", False)
    c_z.set_editor_property("b", True)
    mat_lib.connect_material_expressions(wp_c, "", c_z, "")

    # Octave 1: primary scale slow drift
    c_sc1 = expr(m, unreal.MaterialExpressionMultiply, -780, -140)
    c_sc1.set_editor_property("const_b", 0.00017)
    mat_lib.connect_material_expressions(c_xy, "", c_sc1, "A")
    c_pan1 = expr(m, unreal.MaterialExpressionPanner, -620, -140)
    c_pan1.set_editor_property("speed_x", 0.0012)
    c_pan1.set_editor_property("speed_y", 0.0007)
    mat_lib.connect_material_expressions(c_sc1, "", c_pan1, "Coordinate")
    c_tex1 = make_tex(m, tex["T_CloudSea_BaseColor"], -420, -160)
    mat_lib.connect_material_expressions(c_pan1, "", c_tex1, "UVs")

    # Octave 2: rotated 37 deg + incommensurate scale to eliminate ALL repeating grid lines!
    c_rot = expr(m, unreal.MaterialExpressionCustom, -780, 60)
    c_rot.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT2)
    c_rot.set_editor_property("description", "CloudRotUV2")
    ci_uv = unreal.CustomInput()
    ci_uv.set_editor_property("input_name", unreal.Name("XY"))
    c_rot.set_editor_property("inputs", [ci_uv])
    c_rot.set_editor_property("code", "float2 p = XY * 0.000063;\nreturn float2(p.x * 0.7986 - p.y * 0.6018, p.x * 0.6018 + p.y * 0.7986);")
    mat_lib.connect_material_expressions(c_xy, "", c_rot, "XY")
    c_pan2 = expr(m, unreal.MaterialExpressionPanner, -620, 60)
    c_pan2.set_editor_property("speed_x", -0.0006)
    c_pan2.set_editor_property("speed_y", 0.0009)
    mat_lib.connect_material_expressions(c_rot, "", c_pan2, "Coordinate")
    c_tex2 = make_tex(m, tex["T_CloudSea_BaseColor"], -420, 60)
    mat_lib.connect_material_expressions(c_pan2, "", c_tex2, "UVs")

    # Blend both octaves
    c_mix = expr(m, unreal.MaterialExpressionLinearInterpolate, -200, -40)
    c_mix.set_editor_property("const_a", 0.5)
    mat_lib.connect_material_expressions(c_tex1, "R", c_mix, "A")
    mat_lib.connect_material_expressions(c_tex2, "R", c_mix, "B")
    # Actually use simple avg: (t1 + t2) * 0.5
    c_avg_add = expr(m, unreal.MaterialExpressionAdd, -220, -60)
    mat_lib.connect_material_expressions(c_tex1, "R", c_avg_add, "A")
    mat_lib.connect_material_expressions(c_tex2, "R", c_avg_add, "B")
    c_avg = expr(m, unreal.MaterialExpressionMultiply, -100, -60)
    c_avg.set_editor_property("const_b", 0.5)
    mat_lib.connect_material_expressions(c_avg_add, "", c_avg, "A")

    # Smooth height factor h = saturate((WorldPos.z - 360) / 160)
    c_sub = expr(m, unreal.MaterialExpressionSubtract, -780, 220)
    c_sub.set_editor_property("const_b", 360.0)
    mat_lib.connect_material_expressions(c_z, "", c_sub, "A")
    c_div = expr(m, unreal.MaterialExpressionDivide, -620, 220)
    c_div.set_editor_property("const_b", 160.0)
    mat_lib.connect_material_expressions(c_sub, "", c_div, "A")
    c_h = expr(m, unreal.MaterialExpressionClamp, -460, 220)
    mat_lib.connect_material_expressions(c_div, "", c_h, "")

    c_blend_add = expr(m, unreal.MaterialExpressionAdd, -260, 220)
    mat_lib.connect_material_expressions(c_h, "", c_blend_add, "A")
    mat_lib.connect_material_expressions(c_avg, "", c_blend_add, "B")
    c_blend_mul = expr(m, unreal.MaterialExpressionMultiply, -120, 220)
    c_blend_mul.set_editor_property("const_b", 0.5)
    mat_lib.connect_material_expressions(c_blend_add, "", c_blend_mul, "A")
    c_blend = expr(m, unreal.MaterialExpressionClamp, 0, 220)
    mat_lib.connect_material_expressions(c_blend_mul, "", c_blend, "")

    # Cloud troughs: pale pastel sky-blue (0.74, 0.82, 0.90) -> sunlit crests: warm white (0.98, 0.98, 0.99)
    c_col = expr(m, unreal.MaterialExpressionLinearInterpolate, 160, -40)
    mat_lib.connect_material_expressions(make_vec3(m, 0.74, 0.82, 0.90, -40, -240), "", c_col, "A")
    mat_lib.connect_material_expressions(make_vec3(m, 0.98, 0.98, 0.99, -40, -140), "", c_col, "B")
    mat_lib.connect_material_expressions(c_blend, "", c_col, "Alpha")

    # Soft sunlit scatter emissive: color * (0.78 + h * 0.32)
    c_em_s = expr(m, unreal.MaterialExpressionLinearInterpolate, 160, 220)
    c_em_s.set_editor_property("const_a", 0.78)
    c_em_s.set_editor_property("const_b", 1.10)
    mat_lib.connect_material_expressions(c_h, "", c_em_s, "Alpha")
    c_em = expr(m, unreal.MaterialExpressionMultiply, 320, 100)
    mat_lib.connect_material_expressions(c_col, "", c_em, "A")
    mat_lib.connect_material_expressions(c_em_s, "", c_em, "B")

    mat_lib.connect_material_property(c_col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mat_lib.connect_material_property(c_em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat_lib.connect_material_property(make_const(m, 0.98, 160, 340), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat_lib.connect_material_property(make_const(m, 0.0, 160, 420), "", unreal.MaterialProperty.MP_SPECULAR)
    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    mats["cloud_sea"] = m

    # 5. Endless Calm Cerulean Horizon Ocean (outside Room 2 circular window; strictly hidden outside Room 1/2)
    m = new_material("M_OceanHorizon")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    wp_o = expr(m, unreal.MaterialExpressionWorldPosition, -1080, 0)
    o_xy = expr(m, unreal.MaterialExpressionComponentMask, -900, 0)
    o_xy.set_editor_property("r", True)
    o_xy.set_editor_property("g", True)
    o_xy.set_editor_property("b", False)
    mat_lib.connect_material_expressions(wp_o, "", o_xy, "")

    o_sc1 = expr(m, unreal.MaterialExpressionMultiply, -740, -90)
    o_sc1.set_editor_property("const_b", 0.0038)
    mat_lib.connect_material_expressions(o_xy, "", o_sc1, "A")
    o_pan1 = expr(m, unreal.MaterialExpressionPanner, -580, -90)
    o_pan1.set_editor_property("speed_x", 0.0)
    o_pan1.set_editor_property("speed_y", 0.0)
    mat_lib.connect_material_expressions(o_sc1, "", o_pan1, "Coordinate")
    o_nm1 = make_tex(m, tex["T_WaterNormal_A"], -420, -90, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mat_lib.connect_material_expressions(o_pan1, "", o_nm1, "UVs")

    o_sc2 = expr(m, unreal.MaterialExpressionMultiply, -740, 120)
    o_sc2.set_editor_property("const_b", 0.0085)
    mat_lib.connect_material_expressions(o_xy, "", o_sc2, "A")
    o_pan2 = expr(m, unreal.MaterialExpressionPanner, -580, 120)
    o_pan2.set_editor_property("speed_x", 0.0)
    o_pan2.set_editor_property("speed_y", 0.0)
    mat_lib.connect_material_expressions(o_sc2, "", o_pan2, "Coordinate")
    o_nm2 = make_tex(m, tex["T_WaterNormal_B"], -420, 120, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mat_lib.connect_material_expressions(o_pan2, "", o_nm2, "UVs")

    o_nadd = expr(m, unreal.MaterialExpressionAdd, -240, 20)
    mat_lib.connect_material_expressions(o_nm1, "RGB", o_nadd, "A")
    mat_lib.connect_material_expressions(o_nm2, "RGB", o_nadd, "B")
    o_nsoft = expr(m, unreal.MaterialExpressionMultiply, -110, 20)
    mat_lib.connect_material_expressions(o_nadd, "", o_nsoft, "A")
    mat_lib.connect_material_expressions(make_vec3(m, 0.14, 0.14, 1.0, -240, 170), "", o_nsoft, "B")
    o_nm = expr(m, unreal.MaterialExpressionNormalize, 30, 20)
    mat_lib.connect_material_expressions(o_nsoft, "", o_nm, "")

    o_col = expr(m, unreal.MaterialExpressionCustom, -220, -260)
    o_col.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    o_col.set_editor_property("description", "OceanHorizonBaseColor")
    ci_ow = unreal.CustomInput()
    ci_ow.set_editor_property("input_name", unreal.Name("WorldPos"))
    o_col.set_editor_property("inputs", [ci_ow])
    o_col.set_editor_property("code", """
float dist = length(WorldPos.xy - float2(0.0, -2075.0));
float f = smoothstep(45000.0, 380000.0, dist);
return lerp(float3(0.14, 0.38, 0.54), float3(0.56, 0.74, 0.88), f);
""")
    mat_lib.connect_material_expressions(wp_o, "", o_col, "WorldPos")

    o_em = expr(m, unreal.MaterialExpressionCustom, -220, 290)
    o_em.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    o_em.set_editor_property("description", "OceanHorizonEmissive")
    ci_oe = unreal.CustomInput()
    ci_oe.set_editor_property("input_name", unreal.Name("WorldPos"))
    o_em.set_editor_property("inputs", [ci_oe])
    o_em.set_editor_property("code", """
float dist = length(WorldPos.xy - float2(0.0, -2075.0));
float f = smoothstep(45000.0, 380000.0, dist);
return lerp(float3(0.10, 0.28, 0.40), float3(0.52, 0.70, 0.85), f);
""")
    mat_lib.connect_material_expressions(wp_o, "", o_em, "WorldPos")

    cam_o = expr(m, unreal.MaterialExpressionCameraPositionWS, -420, 440)
    o_mask = expr(m, unreal.MaterialExpressionCustom, -220, 440)
    o_mask.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    o_mask.set_editor_property("description", "HideOceanFromUpperFloor")
    ci_cam = unreal.CustomInput()
    ci_cam.set_editor_property("input_name", unreal.Name("CamPos"))
    o_mask.set_editor_property("inputs", [ci_cam])
    o_mask.set_editor_property("code", "return (CamPos.z < 460.0 && CamPos.x > -780.0 && CamPos.y < 680.0) ? 1.0 : 0.0;")
    mat_lib.connect_material_expressions(cam_o, "", o_mask, "CamPos")

    o_otint = make_mpc_param(m, mpc, "OceanTint", -420, -340)
    o_otint_rgb = expr(m, unreal.MaterialExpressionComponentMask, -260, -340)
    o_otint_rgb.set_editor_property("r", True)
    o_otint_rgb.set_editor_property("g", True)
    o_otint_rgb.set_editor_property("b", True)
    o_otint_rgb.set_editor_property("a", False)
    mat_lib.connect_material_expressions(o_otint, "", o_otint_rgb, "")
    o_col_m = expr(m, unreal.MaterialExpressionMultiply, -40, -260)
    mat_lib.connect_material_expressions(o_col, "", o_col_m, "A")
    mat_lib.connect_material_expressions(o_otint_rgb, "", o_col_m, "B")

    o_oes = make_mpc_param(m, mpc, "OceanEmissiveScale", -420, 220)
    o_olf = make_mpc_param(m, mpc, "LightningFlash", -420, 320)
    o_em_mod = expr(m, unreal.MaterialExpressionCustom, -40, 280)
    o_em_mod.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    o_em_mod.set_editor_property("description", "OceanEnvMod")
    o_em_ins = []
    for nm_in in ("Em", "Tint", "Scale", "Flash"):
        ci_x = unreal.CustomInput()
        ci_x.set_editor_property("input_name", unreal.Name(nm_in))
        o_em_ins.append(ci_x)
    o_em_mod.set_editor_property("inputs", o_em_ins)
    o_em_mod.set_editor_property("code", "return Em * Tint * (Scale + Flash * 0.85);")
    mat_lib.connect_material_expressions(o_em, "", o_em_mod, "Em")
    mat_lib.connect_material_expressions(o_otint_rgb, "", o_em_mod, "Tint")
    mat_lib.connect_material_expressions(o_oes, "", o_em_mod, "Scale")
    mat_lib.connect_material_expressions(o_olf, "", o_em_mod, "Flash")

    mat_lib.connect_material_property(o_col_m, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mat_lib.connect_material_property(o_em_mod, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat_lib.connect_material_property(make_const(m, 0.14, 30, -140), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat_lib.connect_material_property(o_nm, "", unreal.MaterialProperty.MP_NORMAL)
    mat_lib.connect_material_property(o_mask, "", unreal.MaterialProperty.MP_OPACITY_MASK)
    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    mats["ocean"] = m

    # 6. Warm-Ivory Overcast Skylight Diffuser Panel (balanced mid-key)
    m = new_material("M_SkylightEmissive")
    mat_lib.connect_material_property(make_vec3(m, 1.15, 1.22, 1.12, -240, 0), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    mats["skylight"] = m

    # 7. Matte Pitch-Dark Void
    m = new_material("M_AbyssDark")
    mat_lib.connect_material_property(make_vec3(m, 0.01, 0.015, 0.018, -240, -100), "", unreal.MaterialProperty.MP_BASE_COLOR)
    mat_lib.connect_material_property(make_const(m, 0.25, -240, 80), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    mats["abyss"] = m

    # 8. Genuine 3D Perlin-Worley VolumeTexture Cumulus Cloud Sea (Reference Image 4)
    m = new_material("M_PoolCoreVolumetricCloud")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("material_domain", unreal.MaterialDomain.MD_VOLUME)
    m.set_editor_property("used_with_volumetric_cloud", True)
    vc_ctint = make_mpc_param(m, mpc, "CloudTint", -820, -420)
    vc_cflash = make_mpc_param(m, mpc, "LightningFlash", -820, -320)
    vc_ccov = make_mpc_param(m, mpc, "CloudCoverage", -820, 420)
    vc_cdens = make_mpc_param(m, mpc, "CloudDensityScale", -820, 520)

    vc_bc = expr(m, unreal.MaterialExpressionCustom, -240, -320)
    vc_bc.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    vc_bc.set_editor_property("description", "CloudTintMod")
    vc_bc_ins = []
    for nm_in in ("Tint", "Flash"):
        ci_x = unreal.CustomInput()
        ci_x.set_editor_property("input_name", unreal.Name(nm_in))
        vc_bc_ins.append(ci_x)
    vc_bc.set_editor_property("inputs", vc_bc_ins)
    vc_bc.set_editor_property("code", "return saturate(Tint.rgb + Flash * float3(0.45, 0.55, 0.70));")
    mat_lib.connect_material_expressions(vc_ctint, "", vc_bc, "Tint")
    mat_lib.connect_material_expressions(vc_cflash, "", vc_bc, "Flash")

    vc_em = expr(m, unreal.MaterialExpressionCustom, -240, -140)
    vc_em.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    vc_em.set_editor_property("description", "CloudLightningEmissive")
    vc_em_ins = []
    for nm_in in ("Flash",):
        ci_x = unreal.CustomInput()
        ci_x.set_editor_property("input_name", unreal.Name(nm_in))
        vc_em_ins.append(ci_x)
    vc_em.set_editor_property("inputs", vc_em_ins)
    vc_em.set_editor_property("code", "return Flash * float3(0.28, 0.36, 0.55);")
    mat_lib.connect_material_expressions(vc_cflash, "", vc_em, "Flash")

    mat_lib.connect_material_property(vc_bc, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mat_lib.connect_material_property(vc_em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    vol_shape = editor_lib.load_asset("/Engine/EngineSky/VolumetricClouds/VT_PerlinWorley_Balanced")
    if vol_shape is None:
        vol_shape = editor_lib.load_asset("/Engine/EngineSky/VolumetricClouds/T_VolumeNoiseShape128")
    vol_erosion = editor_lib.load_asset("/Engine/EngineSky/VolumetricClouds/T_VolumeNoiseErosion32")
    log(
        f"VolCloud textures: shape={vol_shape.get_name() if vol_shape else None} "
        f"(comp={vol_shape.get_editor_property('compression_settings')}, srgb={vol_shape.get_editor_property('srgb')}), "
        f"erosion={vol_erosion.get_name() if vol_erosion else None}"
    )

    wp_vc = expr(m, unreal.MaterialExpressionWorldPosition, -1240, 0)
    t_vc = expr(m, unreal.MaterialExpressionTime, -1240, 180)

    def _make_vol_sample(desc, code, vol_tex, y):
        uv_node = expr(m, unreal.MaterialExpressionCustom, -860, y)
        uv_node.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
        uv_node.set_editor_property("description", desc)
        ci_w = unreal.CustomInput()
        ci_w.set_editor_property("input_name", unreal.Name("WorldPos"))
        ci_t = unreal.CustomInput()
        ci_t.set_editor_property("input_name", unreal.Name("Time"))
        uv_node.set_editor_property("inputs", [ci_w, ci_t])
        uv_node.set_editor_property("code", code)
        mat_lib.connect_material_expressions(wp_vc, "", uv_node, "WorldPos")
        mat_lib.connect_material_expressions(t_vc, "", uv_node, "Time")
        ts = expr(m, unreal.MaterialExpressionTextureSample, -560, y)
        ts.set_editor_property("texture", vol_tex)
        comp_s = vol_tex.get_editor_property("compression_settings")
        is_srgb = bool(vol_tex.get_editor_property("srgb"))
        if comp_s == unreal.TextureCompressionSettings.TC_MASKS:
            st = unreal.MaterialSamplerType.SAMPLERTYPE_MASKS
        elif is_srgb:
            st = unreal.MaterialSamplerType.SAMPLERTYPE_COLOR
        else:
            st = unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR
        ts.set_editor_property("sampler_type", st)
        ts.set_editor_property("mip_value_mode", unreal.TextureMipValueMode.TMVM_MIP_LEVEL)
        ts.set_editor_property("const_mip_value", 0)
        mat_lib.connect_material_expressions(uv_node, "", ts, "UVs")
        return ts

    vc_t1 = _make_vol_sample(
        "CloudUVW_Macro",
        "return WorldPos * float3(1.0/240000.0, 1.0/240000.0, 1.0/170000.0) + float3(Time * 0.0004, Time * 0.0002, 0.0);",
        vol_shape,
        -180,
    )
    vc_t2 = _make_vol_sample(
        "CloudUVW_Med",
        "return WorldPos * float3(1.0/85000.0, 1.0/85000.0, 1.0/75000.0) + float3(-Time * 0.0006, Time * 0.00035, 0.0);",
        vol_shape,
        40,
    )
    vc_t3 = _make_vol_sample(
        "CloudUVW_Ero",
        "return WorldPos * float3(1.0/34000.0, 1.0/34000.0, 1.0/34000.0) + float3(Time * 0.0009, -Time * 0.0006, 0.0);",
        vol_erosion,
        260,
    )

    vc_custom = expr(m, unreal.MaterialExpressionCustom, -220, 60)
    vc_custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT1)
    vc_custom.set_editor_property("description", "PoolCoreCumulus3D")
    c_vc_inputs = []
    for in_name in ("WorldPos", "Macro", "Med", "Ero", "CloudCoverage", "CloudDensityScale"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", unreal.Name(in_name))
        c_vc_inputs.append(ci)
    vc_custom.set_editor_property("inputs", c_vc_inputs)
    vc_custom.set_editor_property("code", """
#if CLOUD_LAYER_PIXEL_SHADER
float h = Parameters.CloudSampleNormAltitudeInLayer;
#else
float h = 0.5;
#endif
// Layer spans Z=-650m (h=0) to Z=+500m (h=1); Room 6 camera at Z=+6.8m (h=0.571)
float2 p = WorldPos.xy * 0.00001;
float rKm = length(p);

// Rich organic domain warp using UE5's 13.6MB VT_PerlinWorley_Balanced (zero grid repetition)
float2 warp1 = (Macro.rg - 0.5) * 1.35 + (Med.rg - 0.5) * 0.40;
float2 pw = p + warp1;

// 3 non-orthogonal organic cloud-bank waves -> natural drifting cumulus banks & open pastel-blue bays
float a1 = sin(pw.x * 1.45 + pw.y * 0.85 + Macro.b * 1.8) * 0.5 + 0.5;
float a2 = sin(-pw.x * 0.72 + pw.y * 1.55 + Macro.r * 2.1) * 0.5 + 0.5;
float a3 = sin((pw.x * 0.95 - pw.y * 1.15) * 2.2 + Med.b * 1.5) * 0.5 + 0.5;
float pw3D = saturate(Macro.r * 0.52 + Macro.g * 0.28 + Med.r * 0.20);
float bankField = saturate((a1 * 0.45 + a2 * 0.45 + a3 * 0.25) * (0.45 + 0.85 * pw3D) - 0.14 + CloudCoverage * 0.85);

// Rolling undulating cloud-sea carpet below the terrace (Z=-580m..-50m, billowing sunlit pillows)
float seaCrest = 0.28 + 0.24 * smoothstep(0.18, 0.85, bankField) + (Med.r - 0.5) * 0.14;
float seaEnv = smoothstep(0.04, 0.16, h) * smoothstep(seaCrest + 0.07, seaCrest - 0.10, h);

// Distance-staged cumulus towers: gentle low billows nearby, majestic layered heads from 1.5km..18km
float distScale = smoothstep(0.85, 2.6, rKm);
float towerCov = smoothstep(0.38 - CloudCoverage * 0.55, 0.82 - CloudCoverage * 0.35, bankField) * distScale;
float summitH = 0.46 + towerCov * (0.36 + 0.14 * a3);

// Tapered rounded dome silhouette (multi-lobed cauliflower crowns, zero boxy vertical cliff walls)
float hNorm = saturate((h - 0.24) / max(0.16, summitH - 0.24));
float domeTaper = 1.0 - pow(hNorm, 1.65) * 0.72;
float vertEnv = smoothstep(0.18, 0.34, h) * smoothstep(summitH + 0.05, summitH - 0.12, h);

// Lush rounded cauliflower billow sculpting (velvety cotton puffs, zero grainy stipple)
float worleyPuffs = saturate(Med.r * 0.48 + Med.g * 0.32 + Med.b * 0.20);
float fineFluff = saturate(Ero.r * 0.65 + Ero.g * 0.35);
float towerRaw = towerCov * domeTaper * vertEnv * 1.55;
float sculpted = towerRaw - (1.0 - worleyPuffs) * (0.32 + 0.26 * hNorm) - (1.0 - fineFluff) * (0.12 + 0.14 * hNorm);

float cloudTower = smoothstep(0.08, 0.42, sculpted);
float cloudSea = smoothstep(0.10, 0.46, seaEnv - (1.0 - worleyPuffs) * 0.24);

float topFade = smoothstep(1.0, 0.93, h);
float density = max(cloudSea * 0.78, cloudTower) * topFade;
return density * 0.022 * CloudDensityScale;
""")
    mat_lib.connect_material_expressions(wp_vc, "", vc_custom, "WorldPos")
    mat_lib.connect_material_expressions(vc_t1, "RGB", vc_custom, "Macro")
    mat_lib.connect_material_expressions(vc_t2, "RGB", vc_custom, "Med")
    mat_lib.connect_material_expressions(vc_t3, "RGB", vc_custom, "Ero")
    mat_lib.connect_material_expressions(vc_ccov, "", vc_custom, "CloudCoverage")
    mat_lib.connect_material_expressions(vc_cdens, "", vc_custom, "CloudDensityScale")
    # In UE 5.9 MD_Volume (VolumetricCloud.usf), Extinction is MP_SUBSURFACE_COLOR (NOT MP_OPACITY)!
    mat_lib.connect_material_property(vc_custom, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)

    vao_ms = None
    vao_gc = None
    vao_gs = None
    try:
        vao = expr(m, unreal.MaterialExpressionVolumetricAdvancedMaterialOutput, 60, 260)
        for prop_name, prop_val in [
            ("multi_scattering_approximation_octave_count", 2),
            ("ground_contribution", True),
            ("gray_scale_material", True),
            ("ray_march_volume_shadow", True),
        ]:
            try:
                vao.set_editor_property(prop_name, prop_val)
            except Exception as pe:
                log(f"VAO prop note ({prop_name}): {pe}")
        try:
            vao_ms = vao.get_editor_property("multi_scattering_approximation_octave_count")
            vao_gc = vao.get_editor_property("ground_contribution")
            vao_gs = vao.get_editor_property("gray_scale_material")
        except Exception as pe:
            log(f"VAO readback note: {pe}")
        for pin_name, val in [
            ("PhaseG", 0.76),
            ("PhaseG2", -0.35),
            ("PhaseBlend", 0.42),
            ("MultiScatteringContribution", 0.92),
            ("MultiScatteringOcclusion", 0.18),
            ("MultiScatteringEccentricity", 0.50),
        ]:
            try:
                mat_lib.connect_material_expressions(make_const(m, val, -220, 280), "", vao, pin_name)
            except Exception as pe:
                log(f"VAO pin note ({pin_name}): {pe}")
    except Exception as e:
        log(f"VAO fallback note: {e}")

    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    log(
        f"M_PoolCoreVolumetricCloud ready: used_with_volumetric_cloud={m.get_editor_property('used_with_volumetric_cloud')}, "
        f"ms_octaves={vao_ms}, ground_contribution={vao_gc}, gray_scale_material={vao_gs}"
    )
    mats["vol_cloud"] = m

    # 9. Translucent Unlit Parallax Falling Rain Curtain Material
    m = new_material("M_RainStreak")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    r_uv = expr(m, unreal.MaterialExpressionTextureCoordinate, -920, -120)
    r_wp = expr(m, unreal.MaterialExpressionWorldPosition, -920, 20)
    r_t = expr(m, unreal.MaterialExpressionTime, -920, 140)
    r_int = make_mpc_param(m, mpc, "RainIntensity", -920, 260)
    r_oes = make_mpc_param(m, mpc, "OceanEmissiveScale", -920, 360)
    r_fl = make_mpc_param(m, mpc, "LightningFlash", -920, 460)
    r_cust = expr(m, unreal.MaterialExpressionCustom, -520, 120)
    r_cust.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT4)
    r_cust.set_editor_property("description", "PoolCoreRainStreaks")
    r_ins = []
    for nm_in in ("UV", "WorldPos", "Time", "RainIntensity", "SkyScale", "Flash"):
        ci_x = unreal.CustomInput()
        ci_x.set_editor_property("input_name", unreal.Name(nm_in))
        r_ins.append(ci_x)
    r_cust.set_editor_property("inputs", r_ins)
    r_cust.set_editor_property("code", """
if (RainIntensity < 0.01) return float4(0.0, 0.0, 0.0, 0.0);
float edgeFade = smoothstep(0.0, 0.08, UV.x) * smoothstep(1.0, 0.92, UV.x)
               * smoothstep(0.0, 0.12, UV.y) * smoothstep(1.0, 0.88, UV.y);
float streaks = 0.0;
[unroll]
for (int i = 0; i < 3; i++)
{
    float fi = (float)i;
    float cols = 38.0 + fi * 24.0;
    float spd = 2.6 + fi * 1.15;
    float slant = 0.085 + fi * 0.025;
    float2 q = float2((WorldPos.x + WorldPos.y) * 0.0042 + WorldPos.z * slant * 0.0042, WorldPos.z * 0.0022 + Time * spd);
    float col = floor(q.x * cols + fi * 13.7);
    float fx = frac(q.x * cols + fi * 13.7);
    float rnd = frac(sin(col * 127.1 + fi * 71.3) * 43758.5453);
    float rnd2 = frac(sin(col * 311.7 + fi * 41.9) * 28471.3127);
    float fy = frac(q.y * (1.2 + rnd2 * 0.9) + rnd);
    float xLine = smoothstep(0.18, 0.0, abs(fx - 0.5));
    float ySeg = smoothstep(0.0, 0.10, fy) * smoothstep(0.46, 0.14, fy);
    float active = step(0.42 - RainIntensity * 0.25, rnd);
    streaks += xLine * ySeg * active * (0.55 - fi * 0.12);
}
float alpha = saturate(streaks * edgeFade * RainIntensity * 0.52);
float lum = lerp(0.28, 0.95, saturate(SkyScale)) + Flash * 1.45;
float3 colRGB = float3(0.76, 0.86, 0.95) * lum;
return float4(colRGB, alpha);
""")
    mat_lib.connect_material_expressions(r_uv, "", r_cust, "UV")
    mat_lib.connect_material_expressions(r_wp, "", r_cust, "WorldPos")
    mat_lib.connect_material_expressions(r_t, "", r_cust, "Time")
    mat_lib.connect_material_expressions(r_int, "", r_cust, "RainIntensity")
    mat_lib.connect_material_expressions(r_oes, "", r_cust, "SkyScale")
    mat_lib.connect_material_expressions(r_fl, "", r_cust, "Flash")
    r_rgb = expr(m, unreal.MaterialExpressionComponentMask, -240, 60)
    r_rgb.set_editor_property("r", True)
    r_rgb.set_editor_property("g", True)
    r_rgb.set_editor_property("b", True)
    r_rgb.set_editor_property("a", False)
    mat_lib.connect_material_expressions(r_cust, "", r_rgb, "")
    r_a = expr(m, unreal.MaterialExpressionComponentMask, -240, 180)
    r_a.set_editor_property("r", False)
    r_a.set_editor_property("g", False)
    r_a.set_editor_property("b", False)
    r_a.set_editor_property("a", True)
    mat_lib.connect_material_expressions(r_cust, "", r_a, "")
    mat_lib.connect_material_property(r_rgb, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat_lib.connect_material_property(r_a, "", unreal.MaterialProperty.MP_OPACITY)
    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    mats["rain_streak"] = m

    # 10. Minimalist Architectural Prop & Buoy Materials
    def make_pbr_mat(mname, rgb, metallic, rough):
        mm = new_material(mname)
        mat_lib.connect_material_property(make_vec3(mm, rgb[0], rgb[1], rgb[2], -240, -120), "", unreal.MaterialProperty.MP_BASE_COLOR)
        mat_lib.connect_material_property(make_const(mm, metallic, -240, 20), "", unreal.MaterialProperty.MP_METALLIC)
        mat_lib.connect_material_property(make_const(mm, rough, -240, 140), "", unreal.MaterialProperty.MP_ROUGHNESS)
        mat_lib.recompile_material(mm)
        editor_lib.save_loaded_asset(mm)
        return mm

    mats["chrome"] = make_pbr_mat("M_Chrome", (0.86, 0.90, 0.92), 0.95, 0.14)
    mats["plastic_chair"] = make_pbr_mat("M_PlasticChair", (0.88, 0.87, 0.84), 0.0, 0.38)
    mats["aluminum"] = make_pbr_mat("M_Aluminum", (0.72, 0.75, 0.78), 0.88, 0.32)
    mats["ball_ivory"] = make_pbr_mat("M_PoolBall_Ivory", (0.90, 0.88, 0.82), 0.0, 0.16)
    mats["ball_aqua"] = make_pbr_mat("M_PoolBall_Aqua", (0.42, 0.76, 0.78), 0.0, 0.18)
    mats["ball_coral"] = make_pbr_mat("M_PoolBall_Coral", (0.86, 0.58, 0.52), 0.0, 0.20)

    mg = new_material("M_DrainGrate")
    gbc = make_tex(mg, tex["T_DrainGrate_BaseColor"], -520, -120)
    gnm = make_tex(mg, tex["T_DrainGrate_Normal"], -520, 160, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mat_lib.connect_material_property(gbc, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mat_lib.connect_material_property(gnm, "RGB", unreal.MaterialProperty.MP_NORMAL)
    mat_lib.connect_material_property(make_const(mg, 0.75, -240, 20), "", unreal.MaterialProperty.MP_METALLIC)
    mat_lib.connect_material_property(make_const(mg, 0.28, -240, 140), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat_lib.recompile_material(mg)
    editor_lib.save_loaded_asset(mg)
    mats["drain_grate"] = mg

    return mats


def spawn_mesh(mesh, loc, rot=(0, 0, 0), scale=(1, 1, 1), mat=None, label=None, mobility=unreal.ComponentMobility.STATIC, mat_curve=None):
    actor = actor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*loc), unreal.Rotator(*rot))
    if label:
        actor.set_actor_label(label)
    comp = actor.static_mesh_component
    comp.set_mobility(mobility)
    comp.set_static_mesh(mesh)
    actor.set_actor_scale3d(unreal.Vector(*scale))
    if mat:
        slot_names = [str(n) for n in comp.get_material_slot_names()]
        if slot_names:
            for idx, sname in enumerate(slot_names):
                if mat_curve is not None and "MatCurve" in sname:
                    comp.set_material(idx, mat_curve)
                else:
                    comp.set_material(idx, mat)
        else:
            comp.set_material(0, mat)
    return actor


def box(mesh_box, cx, cy, cz, sx, sy, sz, mat, label=None):
    return spawn_mesh(mesh_box, (cx, cy, cz), (0, 0, 0), (sx / 100.0, sy / 100.0, sz / 100.0), mat, label)


_LEVEL_RECT_LIGHTS = []


def add_rect_light(loc, rot, w, h, intensity, temp=5800.0, atten=2200.0, cast_shadows=True, vol=0.8):
    actor = actor_sub.spawn_actor_from_class(unreal.RectLight, unreal.Vector(*loc), unreal.Rotator(*rot))
    lc = actor.rect_light_component
    lc.set_mobility(unreal.ComponentMobility.MOVABLE)
    lc.set_editor_property("intensity", float(intensity))
    lc.set_editor_property("source_width", float(w))
    lc.set_editor_property("source_height", float(h))
    lc.set_editor_property("attenuation_radius", float(atten))
    lc.set_editor_property("use_temperature", True)
    lc.set_editor_property("temperature", float(temp))
    lc.set_editor_property("cast_shadows", bool(cast_shadows))
    lc.set_editor_property("volumetric_scattering_intensity", float(vol))
    _LEVEL_RECT_LIGHTS.append((actor, float(intensity)))
    return actor


def disable_collision(actor):
    actor.set_actor_enable_collision(False)
    actor.static_mesh_component.set_collision_profile_name(unreal.Name("NoCollision"))
    actor.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    actor.static_mesh_component.set_cast_shadow(False)


def build_level(meshes, mats, audio_map, bp_water_ctrl=None, bp_buoy=None, bp_drip=None, bp_env_ctrl=None, bp_feat_ctrl=None, env_mpc=None):
    _LEVEL_RECT_LIGHTS.clear()
    ensure_dir("/Game/PoolCore/Maps")
    unreal.EditorLoadingAndSavingUtils.new_blank_map(False)

    m_box = meshes["SM_BeveledBox"]
    m_col = meshes["SM_TiledColumn"]
    m_circ_win = meshes["SM_CircularWindowWall"]
    m_spiral = meshes["SM_SpiralStaircase"]
    m_well = meshes["SM_CeilingWell"]
    m_arch = meshes["SM_DarkArchWall"]
    m_barrel = meshes["SM_BarrelTunnel"]
    m_slanted = meshes["SM_SlantedSkylightWall"]
    m_plaster_win = meshes["SM_PlasterArchWindowWall"]
    m_echo_ceil = meshes["SM_EchoDomeCeiling"]
    m_ladder = meshes["SM_PoolLadder"]
    m_chair = meshes["SM_PoolChair"]
    m_wheel = meshes["SM_SluiceWheel"]
    plane_mesh = editor_lib.load_asset("/Engine/BasicShapes/Plane")

    tile_w = mats["porcelain_world"]
    tile_m = mats["porcelain_mesh"]
    plaster_w = mats["plaster_world"]
    plaster_m = mats["plaster_mesh"]
    water_mat = mats["water"]
    skylight = mats["skylight"]
    ocean = mats["ocean"]
    vol_cloud_mat = mats["vol_cloud"]

    # ---------------- GLOBAL SERENE DAYLIGHT & NATIVE VOLUMETRIC CLOUD SEA ----------------
    # Sun at 3/4 upper-left key angle (pitch=-40, yaw=-15) so visible cumulus faces glow snowy white
    sun = actor_sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 1400), unreal.Rotator(roll=0, pitch=-40, yaw=-15))
    sun.set_actor_label("Sun_Skylight")
    sc = sun.light_component
    sc.set_mobility(unreal.ComponentMobility.MOVABLE)
    sc.set_editor_property("intensity", 8.0)
    sc.set_editor_property("use_temperature", True)
    sc.set_editor_property("temperature", 5800.0)
    sc.set_editor_property("cast_shadows", True)
    sc.set_editor_property("volumetric_scattering_intensity", 1.0)
    try:
        sc.set_editor_property("atmosphere_sun_light", True)
        sc.set_editor_property("atmosphere_sun_light_index", 0)
        sc.set_editor_property("cast_cloud_shadows", False)
        sc.set_editor_property("cloud_scattered_luminance_scale", unreal.LinearColor(4.2, 4.18, 4.10, 1.0))
    except Exception as e:
        log(f"Sun atmosphere/cloud prop note: {e}")

    # Planet top offset -2.6km so 3D cloud layer (1.95..3.10km => Z=-650m..+500m) frames wide pastel-blue sky above Room 6!
    sa = actor_sub.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, -260000))
    sa.set_actor_label("SkyAtmosphere_CloudSea")
    try:
        sac = sa.sky_atmosphere_component
        sac.set_editor_property("transform_mode", unreal.SkyAtmosphereTransformMode.PLANET_TOP_AT_COMPONENT_TRANSFORM)
        sac.set_editor_property("multi_scattering_factor", 2.0)
        sac.set_editor_property("rayleigh_scattering_scale", 0.033)
        sac.set_editor_property("rayleigh_exponential_distribution", 10.0)
        sac.set_editor_property("mie_scattering_scale", 0.004)
        sac.set_editor_property("mie_anisotropy", 0.80)
        sac.set_editor_property("ground_albedo", unreal.Color(242, 248, 255, 255))
        sac.set_editor_property("sky_luminance_factor", unreal.LinearColor(4.0, 4.95, 6.3, 1.0))
        sac.set_editor_property("height_fog_contribution", 0.20)
    except Exception as e:
        log(f"SkyAtmosphere tune note: {e}")

    # Genuine 3D Perlin-Worley VolumetricCloud sea of clouds (Z=-650m..+500m, 1.15km thick)
    vc = actor_sub.spawn_actor_from_class(unreal.VolumetricCloud, unreal.Vector(0, 0, 0))
    vc.set_actor_label("VolumetricCloud_SeaOfClouds")
    vcc = vc.volumetric_cloud_component
    vcc.set_layer_bottom_altitude(1.95)
    vcc.set_layer_height(1.15)
    vcc.set_tracing_start_max_distance(350.0)
    vcc.set_tracing_start_distance_from_camera(0.25)
    vcc.set_tracing_max_distance(22.0)
    vcc.set_view_sample_count_scale(3.5)
    vcc.set_shadow_view_sample_count_scale(3.0)
    vcc.set_shadow_tracing_distance(1.6)
    vcc.set_sky_light_cloud_bottom_occlusion(0.0)
    vcc.set_visible_in_real_time_sky_captures(False)
    vcc.set_ground_albedo(unreal.Color(242, 248, 255, 255))
    vcc.setb_use_per_sample_atmospheric_light_transmittance(True)
    vcc.set_editor_property("aerial_pespective_rayleigh_scattering_start_distance", 6.0)
    vcc.set_editor_property("aerial_pespective_rayleigh_scattering_fade_distance", 14.0)
    vcc.set_editor_property("aerial_pespective_mie_scattering_start_distance", 8.0)
    vcc.set_editor_property("aerial_pespective_mie_scattering_fade_distance", 16.0)
    vcc.set_material(vol_cloud_mat)

    sky = actor_sub.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 1500))
    sky_c = sky.light_component
    sky_c.set_mobility(unreal.ComponentMobility.MOVABLE)
    sky_c.set_editor_property("real_time_capture", True)
    sky_c.set_editor_property("intensity", 0.09)

    fog = actor_sub.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 100))
    fc = fog.component
    fc.set_editor_property("fog_density", 0.0004)
    fc.set_editor_property("fog_height_falloff", 0.02)
    fc.set_editor_property("fog_max_opacity", 0.0)
    fc.set_editor_property("enable_volumetric_fog", True)
    fc.set_editor_property("volumetric_fog_scattering_distribution", 0.65)
    fc.set_editor_property("volumetric_fog_distance", 4500.0)
    fc.set_editor_property("volumetric_fog_extinction_scale", 0.35)
    try:
        fc.set_editor_property("fog_inscattering_luminance", unreal.LinearColor(0.72, 0.80, 0.88, 1.0))
    except Exception:
        pass

    ppv = actor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 200))
    ppv.set_actor_label("PPV_PhotorealDSLR")
    ppv.unbound = True
    s = ppv.settings
    s.override_auto_exposure_method = True
    s.auto_exposure_method = unreal.AutoExposureMethod.AEM_HISTOGRAM
    s.override_auto_exposure_min_brightness = True
    s.auto_exposure_min_brightness = 0.25
    s.override_auto_exposure_max_brightness = True
    s.auto_exposure_max_brightness = 4.2
    s.override_auto_exposure_bias = True
    s.auto_exposure_bias = -0.35
    s.override_bloom_intensity = True
    s.bloom_intensity = 0.15
    s.override_bloom_threshold = True
    s.bloom_threshold = 1.4
    s.override_vignette_intensity = True
    s.vignette_intensity = 0.18
    try:
        s.override_dynamic_global_illumination_method = True
        s.dynamic_global_illumination_method = unreal.DynamicGlobalIlluminationMethod.LUMEN
        s.override_reflection_method = True
        s.reflection_method = unreal.ReflectionMethod.LUMEN
        s.override_lumen_ray_lighting_mode = True
        s.lumen_ray_lighting_mode = unreal.LumenRayLightingModeOverride.HIT_LIGHTING
    except Exception:
        pass

    # ---------------- ROOM 1 — CENTRAL HUB: SPIRAL STAIRCASE & DARK ARCHES (Image 5) ----------------
    # Exact 1400x1400 floor (X:-700..700, Y:-700..700) to avoid coplanar overlap with Rooms 2/3/4/5
    box(m_box, 0, 0, -20, 1400, 1400, 40, tile_w, "R1_Floor")
    # Ceiling soffit Z=440..468 (strictly below Room 6's R6_PoolFloor Z=470!) around 80cm-deep SM_CeilingWell
    spawn_mesh(m_well, (0, 0, 0), (0, 0, 0), (1, 1, 1), tile_w, "R1_CeilingWell", mat_curve=tile_m)
    box(m_box, -535, 0, 454, 370, 1440, 28, tile_w, "R1_CeilW")
    box(m_box, 535, 0, 454, 370, 1440, 28, tile_w, "R1_CeilE")
    box(m_box, 0, -535, 454, 700, 370, 28, tile_w, "R1_CeilN")
    box(m_box, 0, 535, 454, 700, 370, 28, tile_w, "R1_CeilS")

    # Central spiral column (r=95cm) + 26-step spiral staircase (Z=0..520)
    spawn_mesh(m_col, (0, 0, 0), (0, 0, 0), (1.36, 1.36, 1.04), tile_m, "R1_SpiralColumn")
    spawn_mesh(m_spiral, (0, 0, 0), (0, 0, 0), (1, 1, 1), tile_m, "R1_SpiralStaircase")

    # 4 dark arched doorway perimeter walls (X=+-700, Y=+-700, exact height 440.0)
    spawn_mesh(m_arch, (0, -700, 0), (0, 0, 0), (1, 1, 1), tile_w, "R1_ArchN", mat_curve=tile_m)
    box(m_box, -510, -700, 220, 420, 70, 440, tile_w)
    box(m_box, 510, -700, 220, 420, 70, 440, tile_w)

    spawn_mesh(m_arch, (0, 700, 0), (0, 0, 0), (1, 1, 1), tile_w, "R1_ArchS", mat_curve=tile_m)
    box(m_box, -510, 700, 220, 420, 70, 440, tile_w)
    box(m_box, 510, 700, 220, 420, 70, 440, tile_w)

    spawn_mesh(m_arch, (-700, 0, 0), (0, 0, 90), (1, 1, 1), tile_w, "R1_ArchW", mat_curve=tile_m)
    box(m_box, -700, -510, 220, 70, 420, 440, tile_w)
    box(m_box, -700, 510, 220, 70, 420, 440, tile_w)

    spawn_mesh(m_arch, (700, 0, 0), (0, 0, 90), (1, 1, 1), tile_w, "R1_ArchE", mat_curve=tile_m)
    box(m_box, 700, -510, 220, 70, 420, 440, tile_w)
    box(m_box, 700, 510, 220, 70, 420, 440, tile_w)

    # Balanced diffused glow from ceiling well + subtle interior fills
    add_rect_light((0, 0, 490), (0, -90, 0), 340, 340, 320.0, 5800.0, 1500.0, True, 0.5)
    add_rect_light((-460, 460, 380), (0, -55, -45), 260, 260, 60.0, 5700.0, 1200.0, False, 0.15)
    add_rect_light((460, -460, 380), (0, -55, 135), 260, 260, 50.0, 5700.0, 1200.0, False, 0.15)

    # ---------------- ROOM 2 — NORTH WING: CIRCULAR OCEAN WINDOW (Image 1) ----------------
    # Dark connecting vestibule (X:-120..120, Y:-820..-680) butt-joined to Room 2 south wall (Y:-860..-820)
    box(m_box, -140, -750, 170, 40, 140, 340, tile_w)
    box(m_box, 140, -750, 170, 40, 140, 340, tile_w)
    box(m_box, 0, -750, 360, 320, 140, 40, tile_w)

    # Sanctuary chamber (X:-500..500, Y:-2040..-840, ceiling Z=440..468 strictly < 470!)
    # Floor extended South to Y=-700 so North vestibule (Y=-800..-700) has ZERO hole!
    box(m_box, 0, -1390, -20, 1080, 1380, 40, tile_w, "R2_Floor")
    box(m_box, 0, -1440, 454, 1080, 1280, 28, tile_w, "R2_Ceiling")
    box(m_box, -520, -1440, 220, 40, 1280, 440, tile_w)
    box(m_box, 520, -1440, 220, 40, 1280, 440, tile_w)
    box(m_box, -320, -840, 220, 400, 40, 440, tile_w)
    box(m_box, 320, -840, 220, 400, 40, 440, tile_w)
    box(m_box, 0, -840, 390, 240, 40, 100, tile_w)

    spawn_mesh(m_col, (-235, -1720, 0), (0, 0, 0), (1.0, 1.0, 0.89), tile_m, "R2_ColumnW")
    spawn_mesh(m_col, (235, -1720, 0), (0, 0, 0), (1.0, 1.0, 0.89), tile_m, "R2_ColumnE")
    spawn_mesh(m_circ_win, (0, -2040, 0), (0, 0, 0), (1.0, 1.0, 0.95652), tile_w, "R2_CircularWindow", mat_curve=tile_m)

    # Endless 12x12 km calm ocean horizon strictly outside Room 2 window (hidden outside Room 1/2!)
    ocean_plane = spawn_mesh(plane_mesh, (0, -602075, 38), (0, 0, 0), (12000.0, 12000.0, 1.0), ocean, "R2_OceanHorizon")
    disable_collision(ocean_plane)
    add_rect_light((0, -2220, 220), (0, -12, 90), 300, 300, 380.0, 6500.0, 2400.0, True, 0.45)
    add_rect_light((0, -1100, 340), (0, -65, -90), 280, 280, 55.0, 6000.0, 1300.0, False, 0.15)

    # ---------------- ROOM 3 — EAST WING: FLOODED BARREL-VAULT DARK TUNNEL (Image 6) ----------------
    # Single unbroken floor X:700..2225 covering entrance hall AND entire barrel tunnel (no void, no Z-fight!)
    box(m_box, 1462.5, 0, -20, 1525, 720, 40, tile_w, "R3_Floor")
    box(m_box, 1025, 0, 400, 720, 720, 40, tile_w, "R3_Ceiling")
    box(m_box, 1025, -340, 190, 720, 40, 380, tile_w)
    box(m_box, 1025, 340, 190, 720, 40, 380, tile_w)
    # Low tiled bench along North wall
    box(m_box, 1030, -280, 34, 580, 80, 68, tile_w, "R3_Bench")
    # Warm diagonal sunlit shaft across entrance hall & water (tightened so it stays out of the dark tunnel)
    r3_light = add_rect_light((900, 260, 285), (0, -34, -84), 260, 190, 320.0, 5200.0, 780.0, True, 0.40)
    try:
        r3_lc = r3_light.rect_light_component
        r3_lc.set_editor_property("barn_door_angle", 48.0)
        r3_lc.set_editor_property("barn_door_length", 45.0)
        r3_lc.set_editor_property("indirect_lighting_intensity", 0.25)
    except Exception as e:
        log(f"Room 3 RectLight barn-door note: {e}")

    # Semicircular barrel-vault tunnel plunging into total darkness (X:1350..2250)
    spawn_mesh(m_barrel, (1350, 0, 0), (0, 0, 0), (1, 1, 1), tile_w, "R3_BarrelTunnel", mat_curve=tile_m)
    # Dark 90° turnaround & South return corridor connecting into Room 4's East dark arch (2100, 1100)
    box(m_box, 2405, 470, -20, 360, 1660, 40, tile_w, "R3_TurnFloor")
    box(m_box, 2405, 470, 340, 360, 1660, 40, tile_w, "R3_TurnCeil")
    box(m_box, 2405, -340, 170, 390, 40, 340, tile_w)
    box(m_box, 2580, 470, 170, 40, 1660, 340, tile_w)
    box(m_box, 2405, 1280, 170, 390, 40, 340, tile_w)
    box(m_box, 2230, 630, 170, 40, 620, 340, tile_w)
    # East vestibule floor strictly X:2100..2225 (zero coplanar overlap with R3_TurnFloor!)
    box(m_box, 2162.5, 1100, -20, 125, 380, 40, tile_w, "R3_VestibuleFloor")
    box(m_box, 2175, 1100, 340, 190, 380, 40, tile_w)
    box(m_box, 2175, 920, 170, 190, 40, 340, tile_w)
    box(m_box, 2175, 1280, 170, 190, 40, 340, tile_w)

    # ---------------- ROOM 4 — SOUTH WING: PITCHED ROOF SLANTED SKYLIGHTS (Image 3) ----------------
    box(m_box, 700, 1400, -38, 2880, 1480, 40, tile_w, "R4_PoolFloor")
    box(m_box, -420, 820, 20, 560, 240, 76, tile_w, "R4_WalkNW")
    box(m_box, 1120, 820, 20, 1960, 240, 76, tile_w, "R4_WalkNE")
    box(m_box, 0, 890, 20, 280, 100, 76, tile_w, "R4_WalkNMid")
    box(m_box, -562.5, 1520, 20, 285, 1160, 76, tile_w, "R4_WalkW")
    box(m_box, 1160, 1310, 20, 1320, 260, 76, tile_w, "R4_Peninsula")
    box(m_box, 1960, 1190, 20, 280, 500, 76, tile_w, "R4_EastLand")

    box(m_box, 0, 735, 0.5, 280, 70, 37, tile_w, "R4_StairArch_1")
    box(m_box, 0, 805, 10.0, 280, 70, 56, tile_w, "R4_StairArch_2")
    for i, top_z in enumerate([39.0, 20.0, 1.0]):
        sz = top_z + 18.0
        box(m_box, -100, 965 + i * 50, -18.0 + sz * 0.5, 240, 50, sz, tile_w, f"R4_StairN_{i}")
    for i, top_z in enumerate([39.0, 20.0, 1.0]):
        sz = top_z + 18.0
        box(m_box, -395 + i * 50, 1520, -18.0 + sz * 0.5, 50, 240, sz, tile_w, f"R4_StairW_{i}")
    for i, top_z in enumerate([39.0, 20.0, 1.0]):
        sz = top_z + 18.0
        box(m_box, 475 - i * 50, 1310, -18.0 + sz * 0.5, 50, 260, sz, tile_w, f"R4_StairPen_{i}")
    box(m_box, 2125, 1100, 19.5, 50, 220, 39, tile_w, "R4_StairE_1")
    box(m_box, 2175, 1100, 10.0, 50, 220, 20, tile_w, "R4_StairE_2")

    # West arched portal leading to Room 7 Cathedral Echo Dome
    spawn_mesh(m_arch, (-740, 1520, 0), (0, 0, 90), (1, 1, 1), tile_w, "R4_WestEchoArch", mat_curve=tile_m)
    box(m_box, -740, 1520, 29, 70, 600, 58, tile_w, "R4_WestArchPlinth")
    box(m_box, -740, 940, 380, 70, 560, 800, tile_w)
    box(m_box, -740, 2000, 380, 70, 360, 800, tile_w)
    box(m_box, -740, 1520, 610, 70, 600, 340, tile_w)
    box(m_box, 1400, 700, 370, 1400, 70, 780, tile_w)
    # Upper North fill seals Z=440..760 above lowered R1_ArchS (zero horizontal crack!)
    box(m_box, 0, 700, 600, 1400, 70, 320, tile_w, "R4_NorthUpperFill")
    spawn_mesh(m_arch, (2100, 1100, 0), (0, 0, 90), (1, 1, 1), tile_w, "R4_EastDarkArch", mat_curve=tile_m)
    box(m_box, 2100, 1100, -10, 70, 600, 20, tile_w, "R4_EastArchPlinth")
    box(m_box, 2100, 750, 370, 70, 100, 780, tile_w)
    box(m_box, 2100, 1790, 380, 70, 780, 800, tile_w)
    box(m_box, 2100, 1100, 610, 70, 600, 340, tile_w)
    box(m_box, 700, 1220, 760, 2880, 1080, 40, tile_w, "R4_Ceiling")
    box(m_box, 700, 2110, 82, 2880, 75, 200, tile_w, "R4_SouthKnee")
    # SM_SlantedSkylightWall slopes toward -Y in UE5 -> yaw=0 faces Room 4 interior cleanly (inner miter Y=1678, Z=740)!
    spawn_mesh(m_slanted, (700, 2145, 42), (0, 0, 0), (1.0, 1.0, 1.0), tile_m, "R4_SlantedSkylights")
    for sx_off in [-1015.0, -507.5, 0.0, 507.5, 1015.0]:
        lx = 700.0 + sx_off
        add_rect_light((lx, 2070, 409), (0, -34, -90), 240, 260, 360.0, 5400.0, 2200.0, True, 0.55)

    # ---------------- ROOM 5 — WEST WING: WARM PLASTER ARCHED WINDOWS (Image 2) ----------------
    # Complete enclosed West passage X:-850..-700 (floor, walls, ceiling + full-span entry steps)
    box(m_box, -775, 0, -20, 150, 320, 40, tile_w, "R5_PassageFloor")
    box(m_box, -775, -140, 170, 170, 40, 340, tile_w, "R5_PassageWallN")
    box(m_box, -775, 140, 170, 170, 40, 340, tile_w, "R5_PassageWallS")
    box(m_box, -775, 0, 360, 170, 320, 40, tile_w, "R5_PassageCeil")
    box(m_box, -737.5, 0, 8.5, 75, 220, 17, plaster_w, "R5_StairEntry_1")
    box(m_box, -812.5, 0, 17.0, 75, 220, 34, plaster_w, "R5_StairEntry_2")

    box(m_box, -1425, 0, -42, 720, 660, 40, plaster_w, "R5_PoolFloor")
    box(m_box, -970, 0, 14, 240, 1140, 72, plaster_w, "R5_DeckE")
    box(m_box, -1880, 0, 14, 240, 1140, 72, plaster_w, "R5_DeckW")
    box(m_box, -1425, -430, 14, 670, 240, 72, plaster_w, "R5_DeckN")
    box(m_box, -1425, 430, 14, 670, 240, 72, plaster_w, "R5_DeckS")
    box(m_box, -1115, 0, 2, 50, 280, 48, plaster_w, "R5_StairE_1")
    box(m_box, -1165, 0, -10, 50, 280, 24, plaster_w, "R5_StairE_2")
    box(m_box, -1735, 0, 2, 50, 280, 48, plaster_w, "R5_StairW_1")
    box(m_box, -1685, 0, -10, 50, 280, 24, plaster_w, "R5_StairW_2")

    # Ceiling Z=440..468 strictly < 470 so plaster NEVER pokes through Room 6's sky pool!
    box(m_box, -1425, 0, 454, 1220, 1180, 28, plaster_w, "R5_Ceiling")
    box(m_box, -1425, 550, 220, 1220, 55, 440, plaster_w)
    box(m_box, -2000, 0, 220, 55, 1180, 440, plaster_w)
    box(m_box, -850, -330, 220, 55, 440, 440, plaster_w)
    box(m_box, -850, 330, 220, 55, 440, 440, plaster_w)
    box(m_box, -850, 0, 380, 55, 220, 120, plaster_w)
    spawn_mesh(m_plaster_win, (-1425, -550, 0), (0, 0, 0), (1.0, 1.0, 0.91667), plaster_w, "R5_ArchWindows", mat_curve=plaster_m)
    for wx in [-1645, -1205]:
        add_rect_light((wx, -680, 250), (0, -22, 90), 190, 260, 280.0, 5300.0, 1800.0, True, 0.45)

    # ---------------- ROOM 6 — UPPER LEVEL: ABOVE-THE-CLOUDS OPEN SKY POOL (Expanded 1100x1100, 78cm deep, shifted East!) ----------------
    # Lower stairwell landing (Z=480..520, top 520) X:-480..960, Y:-410..500 minus stairwell hole X:-350..350, Y:-350..350
    box(m_box, 655, 45, 500, 610, 910, 40, tile_w, "R6_DeckE")                # X:350..960, Y:-410..500
    box(m_box, -415, 45, 500, 130, 910, 40, tile_w, "R6_DeckW_Land")          # X:-480..-350, Y:-410..500
    box(m_box, 0, 425, 500, 700, 150, 40, tile_w, "R6_DeckS")                 # X:-350..350, Y:350..500
    box(m_box, 0, -380, 500, 700, 60, 40, tile_w, "R6_DeckN_Land")            # X:-350..350, Y:-410..-350

    # ONE single solid straight step (Z=480..540, zero coplanar bottom face, zero L-corner shadow acne!)
    box(m_box, 240, -435, 510, 1440, 50, 60, tile_w, "R6_StepToNorthTerrace") # X:-480..960, Y:-460..-410, Z:480..540

    # Elevated sky pool terrace (Z=476..560, top 560) framing 1100x1100cm pool X:-480..620, Y:-1660..-560
    box(m_box, 240, -510, 518, 1440, 100, 84, tile_w, "R6_DeckSouthRim")      # X:-480..960, Y:-560..-460
    box(m_box, 790, -1110, 518, 340, 1100, 84, tile_w, "R6_DeckEastPool")     # X:620..960, Y:-1660..-560

    # Deep sky pool floor (Z=470..476 strictly above 1F ceilings Z=468, Water_SkyPool Z=554 -> 78cm waist-deep!)
    box(m_box, 60, -1120, 473, 1160, 1160, 6, tile_w, "R6_PoolFloor")         # X:-520..640, Y:-1700..-540, top Z=476
    # 3 submerged entry steps directly ahead of stairwell exit (equal 21cm risers into 78cm deep turquoise water)
    box(m_box, -100, -587.5, 507.5, 280, 55, 63, tile_w, "R6_PoolStep_1")     # X:-240..40, top Z=539 (15cm deep)
    box(m_box, -100, -642.5, 497.0, 280, 55, 42, tile_w, "R6_PoolStep_2")     # X:-240..40, top Z=518 (36cm deep)
    box(m_box, -100, -697.5, 486.5, 280, 55, 21, tile_w, "R6_PoolStep_3")     # X:-240..40, top Z=497 (57cm deep)

    # Stairwell protective guard walls (85cm tall, top Z=605, zero corner overlap, wide NW exit gap at top of spiral stairs)
    box(m_box, 350, 0, 562.5, 22, 722, 85, tile_w, "R6_GuardE")               # X:339..361, Y:-361..361
    box(m_box, -350, 120.5, 562.5, 22, 481, 85, tile_w, "R6_GuardW")          # X:-361..-339, Y:-120..361
    box(m_box, 0, 350, 562.5, 678, 22, 85, tile_w, "R6_GuardS")               # X:-339..339, Y:339..361
    box(m_box, 99.5, -350, 562.5, 479, 22, 85, tile_w, "R6_GuardN")           # X:-140..339, Y:-361..-339

    # Shifted enclosure walls, roof (X:-520..1010, clears Room 5 right window!), parapets & 2 West pillars
    box(m_box, 985, -587.5, 738, 50, 2225, 524, tile_w, "R6_WallE")           # X:960..1010, Y:-1700..525, Z:476..1000
    box(m_box, 220, 500, 738, 1480, 50, 524, tile_w, "R6_WallS")              # X:-520..960, Y:475..525, Z:476..1000
    box(m_box, 245, -587.5, 1020, 1530, 2225, 40, tile_w, "R6_Roof")          # X:-520..1010, Y:-1700..525, Z:1000..1040
    box(m_box, -430, -1610, 738, 100, 100, 524, tile_w, "R6_PillarCorner")    # NW pool corner, Z:476..1000
    box(m_box, -430, -340, 760, 100, 100, 480, tile_w, "R6_PillarWest")       # on R6_DeckW_Land (Z=520..1000)
    box(m_box, -500, -612.5, 560.5, 40, 2175, 169, tile_w, "R6_ParapetW")     # X:-520..-480, Y:-1700..475, Z:476..645
    box(m_box, 240, -1680, 560.5, 1440, 40, 169, tile_w, "R6_ParapetN")       # X:-480..960, Y:-1700..-1660, Z:476..645

    # Soft sky-bounce illuminating roof underside & NE parapet + overhead sky-pool fill
    add_rect_light((70, -1110, 740), (0, 35, 45), 620, 620, 300.0, 6400.0, 2800.0, False, 0.25)
    add_rect_light((420, -1110, 820), (0, 18, -35), 520, 520, 220.0, 6400.0, 2400.0, False, 0.25)
    add_rect_light((70, -1110, 920), (0, -68, 45), 760, 760, 240.0, 6200.0, 2200.0, True, 0.20)

    # ---------------- ROOM 7 — SW WING: CATHEDRAL ECHO DOME ROTUNDA ----------------
    # Dry vaulted connector corridor from R4_WestEchoArch (X:-960..-775, Y:1400..1640)
    box(m_box, -867.5, 1520, 20, 185, 260, 76, tile_w, "R7_CorridorFloor")
    box(m_box, -867.5, 1380, 180, 220, 40, 360, tile_w, "R7_CorridorWallN")
    box(m_box, -867.5, 1660, 180, 220, 40, 360, tile_w, "R7_CorridorWallS")
    box(m_box, -867.5, 1520, 340, 220, 320, 40, tile_w, "R7_CorridorCeil")

    # Echo Dome Pool Basin (center -1640, 1520, 1400x1400, floor top Z=-32 -> 74cm waist-deep water)
    box(m_box, -1640, 1520, -52, 1400, 1400, 40, tile_w, "R7_PoolFloor")
    # 4 perimeter dry colonnade walkways (top Z=58, width 180cm)
    box(m_box, -1050, 1520, 20, 180, 1400, 76, tile_w, "R7_WalkE")
    box(m_box, -2230, 1520, 20, 180, 1400, 76, tile_w, "R7_WalkW")
    box(m_box, -1640, 930, 20, 1000, 180, 76, tile_w, "R7_WalkN")
    box(m_box, -1640, 2110, 20, 1000, 180, 76, tile_w, "R7_WalkS")
    # Submerged entry steps (East & West)
    for i, top_z in enumerate([39.0, 20.0, 1.0]):
        sz = top_z + 32.0
        box(m_box, -1165 - i * 50, 1520, -32.0 + sz * 0.5, 50, 240, sz, tile_w, f"R7_StairE_{i}")
        box(m_box, -2115 + i * 50, 1520, -32.0 + sz * 0.5, 50, 240, sz, tile_w, f"R7_StairW_{i}")
    # Central dry pedestal dais under the open circular oculus
    box(m_box, -1640, 1520, -5, 360, 360, 54, tile_w, "R7_CenterPlinth")
    box(m_box, -1640, 1520, 36, 240, 240, 28, tile_w, "R7_CenterDais")
    # 4 outer enclosure walls (Z=0..760)
    box(m_box, -2340, 1520, 380, 40, 1440, 760, tile_w, "R7_WallW")
    box(m_box, -1640, 820, 380, 1440, 40, 760, tile_w, "R7_WallN")
    box(m_box, -1640, 2220, 380, 1440, 40, 760, tile_w, "R7_WallS")
    box(m_box, -960, 1110, 380, 40, 580, 760, tile_w, "R7_WallE_N")
    box(m_box, -960, 1930, 380, 40, 580, 760, tile_w, "R7_WallE_S")
    box(m_box, -960, 1520, 550, 40, 240, 420, tile_w, "R7_WallE_Top")
    # 8 monolithic perimeter columns (Z=0..760)
    for cx_r7 in [-2190, -1640, -1090]:
        for cy_r7 in [970, 1520, 2070]:
            if cx_r7 == -1640 and cy_r7 == 1520:
                continue
            spawn_mesh(m_col, (cx_r7, cy_r7, 0), (0, 0, 0), (1.1, 1.1, 1.52), tile_m, f"R7_Col_{cx_r7}_{cy_r7}")
    # Echo Dome ceiling slab with open circular oculus drum (Z=760..940)
    spawn_mesh(m_echo_ceil, (-1640, 1520, 0), (0, 0, 0), (1, 1, 1), tile_w, "R7_EchoDomeCeiling", mat_curve=tile_m)
    # 2 RectLights -> total 18 RectLights wired to BP_EnvironmentController
    add_rect_light((-1640, 1520, 890), (0, -90, 0), 420, 420, 420.0, 6200.0, 1900.0, True, 0.55)
    add_rect_light((-1640, 1520, 420), (0, -65, 45), 360, 360, 65.0, 5900.0, 1400.0, False, 0.15)

    # ---------------- EXACT NON-OVERLAPPING SINGLE-LAYER WATER PLANES ----------------
    w_main = spawn_mesh(plane_mesh, (0, 0, 42), (0, 0, 0), (14.0, 14.0, 1.0), water_mat, "Water_Main", unreal.ComponentMobility.MOVABLE)
    disable_collision(w_main)
    w_planes = {}
    for w_lbl, w_loc, w_sc in [
        ("Water_Room2", (0, -1362.5, 42), (10.4, 13.25, 1.0)),
        ("Water_Room3_Main", (1640, 0, 42), (18.8, 6.8, 1.0)),
        ("Water_Room3_Turn", (2340, 810, 42), (4.8, 9.4, 1.0)),
        ("Water_Room4", (690, 1400, 42), (28.2, 14.0, 1.0)),
        ("Water_Room5", (-1350, 0, 42), (13.0, 11.0, 1.0)),
        ("Water_Room7", (-1640, 1520, 42), (10.4, 10.4, 1.0)),
    ]:
        wp = spawn_mesh(plane_mesh, w_loc, (0, 0, 0), w_sc, water_mat, w_lbl, unreal.ComponentMobility.MOVABLE)
        disable_collision(wp)
        w_planes[w_lbl] = wp

    w_sky = spawn_mesh(plane_mesh, (70, -1110, 554), (0, 0, 0), (11.04, 11.04, 1.0), water_mat, "Water_SkyPool", unreal.ComponentMobility.MOVABLE)
    disable_collision(w_sky)

    # ---------------- MINIMALIST ARCHITECTURAL PROPS ----------------
    for lbl, loc, yaw in [
        ("Prop_Ladder_R4", (780, 940, 58), 90),
        ("Prop_Ladder_R5", (-1090, -180, 50), 180),
        ("Prop_Ladder_R6", (620, -1320, 560), 180),
    ]:
        spawn_mesh(m_ladder, loc, (0, 0, yaw), (1, 1, 1), mats["chrome"], lbl)
    for lbl, loc, yaw in [
        ("Prop_Chair_R4", (-570, 1780, 58), -28),
        ("Prop_Chair_R6", (780, -820, 560), 155),
    ]:
        spawn_mesh(m_chair, loc, (0, 0, yaw), (1, 1, 1), mats["plastic_chair"], lbl)
    spawn_mesh(m_wheel, (1160, 315, 165), (0, 0, 0), (0.7, 0.7, 0.7), mats["aluminum"], "Prop_SluiceWheel_R3")
    for lbl, loc in [
        ("Prop_Drain_R1", (420, -420, 0.4)),
        ("Prop_Drain_R2", (280, -1480, 0.4)),
        ("Prop_Drain_R4", (-360, 820, 58.4)),
        ("Prop_Drain_R6", (840, -1380, 560.4)),
        ("Prop_Drain_R7", (-1050, 1280, 58.4)),
    ]:
        gr = spawn_mesh(plane_mesh, loc, (0, 0, 0), (0.48, 0.48, 1.0), mats["drain_grate"], lbl)
        disable_collision(gr)

    # ---------------- PLAYER START (Room 1 Image 5 Spiral Column Vista) ----------------
    ps = actor_sub.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(-440, 440, 125), unreal.Rotator(roll=0, pitch=0, yaw=-45))
    ps.set_actor_label("PlayerStart_PoolCore")

    # ---------------- WORLD REVERB & SPATIALIZED POINT AMBIENCES ----------------
    world = level_sub.get_editor_world() if hasattr(level_sub, "get_editor_world") else unreal.EditorLevelLibrary.get_editor_world()
    try:
        ws = world.get_world_settings()
        rs = ws.get_editor_property("default_reverb_settings")
        rs.set_editor_property("apply_reverb", True)
        rs.set_editor_property("reverb_effect", audio_map["reverb_main"])
        rs.set_editor_property("volume", 0.88)
        rs.set_editor_property("fade_time", 1.2)
        ws.set_editor_property("default_reverb_settings", rs)
        log("Configured WorldSettings default reverb: RV_PoolHall_Main (vol=0.88, fade=1.2)")
    except Exception as e:
        log(f"WorldSettings default_reverb_settings note: {e}")

    # Spatialized 3D point ambiences (main indoor/sky pool crossfade is driven by BP_PoolWaterController at pitch=1.0)
    if audio_map.get("ocean_window"):
        amb_win = actor_sub.spawn_actor_from_class(unreal.AmbientSound, unreal.Vector(0, -2060, 180))
        amb_win.set_actor_label("Ambient_OceanWindow")
        ac_win = amb_win.audio_component
        ac_win.set_sound(audio_map["ocean_window"])
        ac_win.set_editor_property("auto_activate", True)
        ac_win.set_editor_property("volume_multiplier", 0.20)
        ac_win.set_editor_property("pitch_multiplier", 1.0)
        ac_win.set_editor_property("attenuation_settings", audio_map["sa_window"])
        log("Spawned spatialized Ambient_OceanWindow at (0, -2060, 180)")

    if audio_map.get("tunnel_drip"):
        amb_tun = actor_sub.spawn_actor_from_class(unreal.AmbientSound, unreal.Vector(1850, 0, 140))
        amb_tun.set_actor_label("Ambient_DarkTunnel")
        ac_tun = amb_tun.audio_component
        ac_tun.set_sound(audio_map["tunnel_drip"])
        ac_tun.set_editor_property("auto_activate", True)
        ac_tun.set_editor_property("volume_multiplier", 0.26)
        ac_tun.set_editor_property("pitch_multiplier", 1.0)
        ac_tun.set_editor_property("attenuation_settings", audio_map["sa_tunnel"])
        log("Spawned spatialized Ambient_DarkTunnel at (1850, 0, 140)")

    # ---------------- WATER PHYSICS, RIPPLES & FOOTSTEP AUDIO CONTROLLER ----------------
    wc = None
    if bp_water_ctrl:
        wc = actor_sub.spawn_actor_from_class(bp_water_ctrl.generated_class(), unreal.Vector(0, 0, 0))
        wc.set_actor_label("PoolWater_PhysicsAndAudioController")
        wc.set_editor_property("WaterActorMain", w_main)
        wc.set_editor_property("WaterActorRoom2", w_planes["Water_Room2"])
        wc.set_editor_property("WaterActorRoom3A", w_planes["Water_Room3_Main"])
        wc.set_editor_property("WaterActorRoom3B", w_planes["Water_Room3_Turn"])
        wc.set_editor_property("WaterActorRoom4", w_planes["Water_Room4"])
        wc.set_editor_property("WaterActorRoom5", w_planes["Water_Room5"])
        wc.set_editor_property("WaterActorSouth", w_sky)
        wc.set_editor_property("WaterActorRoom7", w_planes["Water_Room7"])
        log("Spawned PoolWater_PhysicsAndAudioController linked to all 8 water planes across 7 rooms")

    # ---------------- 4 INTERACTIVE FLOATING POOL BALLS ----------------
    if bp_buoy:
        buoy_specs = [
            ("FloatingBuoy_R4_Ivory", (360.0, 1620.0, 44.0), 42.0, 0.0, 0.44, mats["ball_ivory"]),
            ("FloatingBuoy_R4_Aqua", (920.0, 1780.0, 44.0), 42.0, 1.8, 0.34, mats["ball_aqua"]),
            ("FloatingBuoy_R6_Coral", (-140.0, -1180.0, 556.0), 554.0, 3.1, 0.42, mats["ball_coral"]),
            ("FloatingBuoy_R7_Ivory", (-1420.0, 1720.0, 44.0), 42.0, 4.4, 0.48, mats["ball_ivory"]),
        ]
        for b_lbl, b_loc, b_wz, b_ph, b_sc, b_mat in buoy_specs:
            buoy = actor_sub.spawn_actor_from_class(bp_buoy.generated_class(), unreal.Vector(*b_loc))
            buoy.set_actor_label(b_lbl)
            buoy.set_editor_property("WaterZ", float(b_wz))
            buoy.set_editor_property("FloatPhase", float(b_ph))
            if wc is not None:
                buoy.set_editor_property("WaterCtrl", wc)
            b_comp = buoy.get_component_by_class(unreal.StaticMeshComponent)
            if b_comp is not None:
                b_comp.set_material(0, b_mat)
                b_comp.set_editor_property("relative_scale3d", unreal.Vector(b_sc, b_sc, b_sc))
        log(f"Spawned {len(buoy_specs)} interactive floating buoys linked to WaterCtrl")

    # ---------------- 3 AMBIENT CEILING DRIPPERS ----------------
    if bp_drip:
        drip_specs = [
            ("CeilingDrip_R3", (1310.0, -80.0, 378.0), 378.0, 42.0, 4.2),
            ("CeilingDrip_R4", (1100.0, 1080.0, 738.0), 738.0, 42.0, 5.4),
            ("CeilingDrip_R7", (-1490.0, 1520.0, 920.0), 920.0, 42.0, 3.8),
        ]
        for d_lbl, d_loc, d_sz, d_wz, d_iv in drip_specs:
            dr = actor_sub.spawn_actor_from_class(bp_drip.generated_class(), unreal.Vector(*d_loc))
            dr.set_actor_label(d_lbl)
            dr.set_editor_property("StartZ", float(d_sz))
            dr.set_editor_property("WaterZ", float(d_wz))
            dr.set_editor_property("DropInterval", float(d_iv))
            if wc is not None:
                dr.set_editor_property("WaterCtrl", wc)
        log(f"Spawned {len(drip_specs)} ambient ceiling drippers")

    # ---------------- HANDHELD FLASHLIGHT & PHOTO MODE PPV ----------------
    flashlight = actor_sub.spawn_actor_from_class(unreal.SpotLight, unreal.Vector(-440, 440, 140), unreal.Rotator(0, 0, -45))
    flashlight.set_actor_label("Flashlight_Handheld")
    flc = flashlight.spot_light_component
    flc.set_mobility(unreal.ComponentMobility.MOVABLE)
    flc.set_editor_property("intensity", 3200.0)
    flc.set_editor_property("inner_cone_angle", 12.0)
    flc.set_editor_property("outer_cone_angle", 32.0)
    flc.set_editor_property("attenuation_radius", 2400.0)
    flc.set_editor_property("use_temperature", True)
    flc.set_editor_property("temperature", 5200.0)
    flc.set_editor_property("cast_shadows", True)
    flc.set_editor_property("volumetric_scattering_intensity", 0.55)
    flc.set_visibility(False, False)

    ppv_photo = actor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 200))
    ppv_photo.set_actor_label("PPV_PhotoDoF")
    ppv_photo.unbound = True
    ppv_photo.priority = 5.0
    ppv_photo.blend_weight = 0.0
    ps_p = ppv_photo.settings
    ps_p.override_depth_of_field_fstop = True
    ps_p.depth_of_field_fstop = 2.0
    ps_p.override_depth_of_field_focal_distance = True
    ps_p.depth_of_field_focal_distance = 420.0
    ps_p.override_vignette_intensity = True
    ps_p.vignette_intensity = 0.30

    # ---------------- RAIN CURTAIN SHEETS (strictly open-air / exterior windows) ----------------
    rain_mat = mats.get("rain_streak")
    if rain_mat:
        rain_specs = [
            # Outside Room 6 open North (Y<-1700) & West (X<-520) perimeter (strictly outside roof & above 1F ceilings Z=468)
            ("Rain_SkyPool_N_Near", (240, -1800, 880), (90, 0, 0), (20.0, 7.2, 1.0)),
            ("Rain_SkyPool_N_Far", (240, -2080, 880), (90, 0, 0), (24.0, 7.2, 1.0)),
            ("Rain_SkyPool_W_Near", (-620, -650, 880), (90, 0, 90), (26.0, 7.2, 1.0)),
            ("Rain_SkyPool_W_Far", (-900, -650, 880), (90, 0, 90), (29.0, 7.2, 1.0)),
            # Outside Room 2 circular ocean window
            ("Rain_R2_Near", (0, -2160, 250), (90, 0, 0), (8.4, 4.4, 1.0)),
            ("Rain_R2_Far", (0, -2380, 250), (90, 0, 0), (8.4, 4.4, 1.0)),
            # Outside Room 4 slanted skylights
            ("Rain_R4_Skylights", (700, 2240, 440), (90, 0, 0), (27.0, 6.8, 1.0)),
            # Outside Room 5 plaster arched windows
            ("Rain_R5_Near", (-1425, -660, 240), (90, 0, 0), (11.0, 4.4, 1.0)),
            ("Rain_R5_Far", (-1425, -820, 240), (90, 0, 0), (11.0, 4.4, 1.0)),
        ]
        for lbl, loc, rot, sc_xyz in rain_specs:
            rp = spawn_mesh(plane_mesh, loc, rot, sc_xyz, rain_mat, lbl, unreal.ComponentMobility.MOVABLE)
            disable_collision(rp)
        log(f"Spawned {len(rain_specs)} translucent exterior rain curtain planes")

    # ---------------- 24H TIME-OF-DAY & 4-WEATHER CONTROLLER ----------------
    ec = None
    if bp_env_ctrl:
        ec = actor_sub.spawn_actor_from_class(bp_env_ctrl.generated_class(), unreal.Vector(0, 0, 0))
        ec.set_actor_label("PoolCore_EnvironmentController")
        ec.set_editor_property("SunLight", sun)
        ec.set_editor_property("SkyLightActor", sky)
        ec.set_editor_property("SkyAtmosActor", sa)
        ec.set_editor_property("HeightFogActor", fog)
        ec.set_editor_property("EnvMPC", env_mpc)
        for idx, (rl_actor, rl_base) in enumerate(_LEVEL_RECT_LIGHTS[:build_env_system.ENV_RECT_LIGHT_COUNT]):
            ec.set_editor_property(f"RectLight_{idx:02d}", rl_actor)
            ec.set_editor_property(f"BaseInt_{idx:02d}", float(rl_base))
        log(f"Spawned PoolCore_EnvironmentController linked to {len(_LEVEL_RECT_LIGHTS)} RectLights + Sun/Sky/Fog/MPC")

    # ---------------- FLASHLIGHT, PHOTO MODE & ESC/TAB SETTINGS CONTROLLER ----------------
    if bp_feat_ctrl:
        fc = actor_sub.spawn_actor_from_class(bp_feat_ctrl.generated_class(), unreal.Vector(0, 0, 0))
        fc.set_actor_label("PoolCore_PlayerFeatures")
        if ec is not None:
            fc.set_editor_property("EnvCtrl", ec)
        if wc is not None:
            fc.set_editor_property("WaterCtrl", wc)
        fc.set_editor_property("FlashlightActor", flashlight)
        fc.set_editor_property("PhotoPPV", ppv_photo)
        log("Spawned PoolCore_PlayerFeatures linked to Env/Water/Flashlight/PhotoPPV")

    unreal.EditorLoadingAndSavingUtils.save_map(
        level_sub.get_editor_world() if hasattr(level_sub, "get_editor_world") else unreal.EditorLevelLibrary.get_editor_world(),
        MAP_PATH,
    )
    editor_lib.save_directory("/Game/PoolCore", only_if_is_dirty=False, recursive=True)
    log("Lvl_PoolCore (7-room Poolrooms v1.1.0) built and saved cleanly!")


def main():
    log("=== Starting UE 5.9 POOL CORE v1.1.0 7-Room Build ===")
    unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    tex = import_textures()
    meshes = import_meshes()
    audio_map = build_water_system.import_all_audio()
    master_mix = build_player_features.create_master_sound_mix()
    env_mpc = build_env_system.create_env_mpc()
    mats = create_materials(tex, env_mpc)
    droplet_mat = build_water_system.create_splash_droplet_material()
    bp_splash = build_water_system.create_bp_water_splash(droplet_mat)
    bp_water_ctrl = build_water_system.create_bp_water_controller(audio_map, bp_splash)
    bp_buoy = build_water_system.create_bp_floating_buoy(mats["ball_ivory"], bp_water_ctrl)
    bp_drip = build_water_system.create_bp_ceiling_drip(droplet_mat, audio_map, bp_water_ctrl)
    bp_env_ctrl = build_env_system.create_bp_env_controller(audio_map, env_mpc)
    bp_feat_ctrl = build_player_features.create_bp_player_features(bp_env_ctrl, bp_water_ctrl, audio_map, master_mix)
    bp_hud = build_env_system.create_bp_poolcore_hud(bp_env_ctrl, bp_feat_ctrl)
    build_env_system.attach_hud_to_gamemode(bp_hud)
    build_level(meshes, mats, audio_map, bp_water_ctrl, bp_buoy, bp_drip, bp_env_ctrl, bp_feat_ctrl, env_mpc)
    log("=== BUILD COMPLETE ===")


main()

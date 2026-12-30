import os
import unreal

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_AUDIO = os.path.join(PROJECT_ROOT, "RawAssets", "Audio")

AUDIO_PATH = "/Game/PoolCore/Audio"
MAT_PATH = "/Game/PoolCore/Materials"
BP_PATH = "/Game/PoolCore/Blueprints"

asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
editor_lib = unreal.EditorAssetLibrary
mat_lib = unreal.MaterialEditingLibrary
bel = unreal.BlueprintEditorLibrary
bpt = unreal.BlueprintToolset
pin_lib = unreal.BlueprintGraphPinLibrary


def log(msg):
    unreal.log(f"[PoolCore:Water] {msg}")


def ensure_dir(content_path):
    if not editor_lib.does_directory_exist(content_path):
        editor_lib.make_directory(content_path)


def delete_if_exists(asset_path):
    if editor_lib.does_asset_exist(asset_path):
        editor_lib.delete_asset(asset_path)


def import_wav(file_path, dest_path, asset_name, looping=False):
    task = unreal.AssetImportTask()
    task.filename = file_path
    task.destination_path = dest_path
    task.destination_name = asset_name
    task.automated = True
    task.replace_existing = True
    task.save = True
    asset_tools.import_asset_tasks([task])
    imported = list(task.imported_object_paths)
    snd = editor_lib.load_asset(imported[0]) if imported else editor_lib.load_asset(f"{dest_path}/{asset_name}")
    if isinstance(snd, unreal.SoundWave):
        snd.set_editor_property("looping", bool(looping))
        editor_lib.save_loaded_asset(snd)
        log(f"SoundWave ready: {asset_name} (looping={looping})")
    else:
        raise RuntimeError(f"Failed to import SoundWave: {asset_name} from {file_path}")
    return snd


def _set_prop(obj, name, val):
    try:
        obj.set_editor_property(name, val)
        return True
    except Exception as e:
        log(f"  Prop note ({obj.get_class().get_name() if hasattr(obj, 'get_class') else type(obj).__name__}.{name}): {e}")
        return False


def create_sound_attenuation(name, inner_radius, falloff_dist, stereo_spread, lpf_min, lpf_max, lpf_freq_max, reverb_send, reverb_wet_min=0.35, reverb_wet_max=0.68):
    ensure_dir(AUDIO_PATH)
    full_path = f"{AUDIO_PATH}/{name}"
    if editor_lib.does_asset_exist(full_path):
        sa = editor_lib.load_asset(full_path)
    else:
        factory = unreal.SoundAttenuationFactory()
        sa = asset_tools.create_asset(name, AUDIO_PATH, unreal.SoundAttenuation, factory)
    if sa is None:
        raise RuntimeError(f"Failed to create SoundAttenuation: {full_path}")

    settings = sa.get_editor_property("attenuation")
    _set_prop(settings, "attenuate", True)
    _set_prop(settings, "spatialize", True)
    _set_prop(settings, "attenuation_shape_extents", unreal.Vector(float(inner_radius), 0.0, 0.0))
    _set_prop(settings, "falloff_distance", float(falloff_dist))
    _set_prop(settings, "stereo_spread", float(stereo_spread))
    _set_prop(settings, "attenuate_with_lpf", True)
    _set_prop(settings, "lpf_radius_min", float(lpf_min))
    _set_prop(settings, "lpf_radius_max", float(lpf_max))
    _set_prop(settings, "lpf_frequency_at_min", 20000.0)
    _set_prop(settings, "lpf_frequency_at_max", float(lpf_freq_max))
    _set_prop(settings, "enable_reverb_send", True)
    try:
        settings.set_editor_property("reverb_send_method", unreal.ReverbSendMethod.MANUAL)
    except Exception as e:
        log(f"  ReverbSendMethod note ({name}): {e}")
    _set_prop(settings, "manual_reverb_send_level", float(reverb_send))
    _set_prop(settings, "reverb_wet_level_min", float(reverb_wet_min))
    _set_prop(settings, "reverb_wet_level_max", float(reverb_wet_max))
    sa.set_editor_property("attenuation", settings)
    editor_lib.save_loaded_asset(sa)
    log(f"SoundAttenuation ready: {name}")
    return sa


def create_reverb_effect(name, density, diffusion, gain, gain_hf, decay_time, decay_hf_ratio, reflections_gain, reflections_delay, late_gain, late_delay, air_abs_hf):
    ensure_dir(AUDIO_PATH)
    full_path = f"{AUDIO_PATH}/{name}"
    if editor_lib.does_asset_exist(full_path):
        rv = editor_lib.load_asset(full_path)
    else:
        factory = unreal.ReverbEffectFactory()
        rv = asset_tools.create_asset(name, AUDIO_PATH, unreal.ReverbEffect, factory)
    if rv is None:
        raise RuntimeError(f"Failed to create ReverbEffect: {full_path}")

    _set_prop(rv, "density", float(density))
    _set_prop(rv, "diffusion", float(diffusion))
    _set_prop(rv, "gain", float(gain))
    _set_prop(rv, "gain_hf", float(gain_hf))
    _set_prop(rv, "decay_time", float(decay_time))
    _set_prop(rv, "decay_hf_ratio", float(decay_hf_ratio))
    _set_prop(rv, "reflections_gain", float(reflections_gain))
    _set_prop(rv, "reflections_delay", float(reflections_delay))
    _set_prop(rv, "late_gain", float(late_gain))
    _set_prop(rv, "late_delay", float(late_delay))
    _set_prop(rv, "air_absorption_gain_hf", float(air_abs_hf))
    editor_lib.save_loaded_asset(rv)
    log(f"ReverbEffect ready: {name}")
    return rv


def build_randomized_sound_cue(cue_name, waves, pitch_min, pitch_max, vol_min, vol_max, attenuation=None):
    ensure_dir(AUDIO_PATH)
    full_path = f"{AUDIO_PATH}/{cue_name}"
    scs = unreal.get_editor_subsystem(unreal.SoundCueEditorSubsystem)
    if editor_lib.does_asset_exist(full_path):
        cue = editor_lib.load_asset(full_path)
        for old_n in list(scs.get_nodes(cue)):
            try:
                scs.remove_node(cue, old_n)
            except Exception:
                pass
    else:
        cue = scs.create_sound_cue(AUDIO_PATH, cue_name)
    if cue is None:
        raise RuntimeError(f"Failed to create SoundCue: {full_path}")

    mod_node = scs.add_node(cue, unreal.SoundNodeModulator)
    mod_node.set_editor_property("pitch_min", float(pitch_min))
    mod_node.set_editor_property("pitch_max", float(pitch_max))
    mod_node.set_editor_property("volume_min", float(vol_min))
    mod_node.set_editor_property("volume_max", float(vol_max))
    scs.set_root_node(cue, mod_node)

    rnd_node = scs.add_node(cue, unreal.SoundNodeRandom)
    try:
        rnd_node.set_editor_property("randomize_without_replacement", True)
    except Exception:
        pass
    scs.connect_nodes(cue, mod_node, rnd_node, 0)

    for idx, w in enumerate(waves):
        wp = scs.add_node(cue, unreal.SoundNodeWavePlayer)
        wp.set_editor_property("sound_wave", w)
        wp.set_editor_property("looping", False)
        scs.connect_nodes(cue, rnd_node, wp, idx)

    if attenuation is not None:
        _set_prop(cue, "attenuation_settings", attenuation)

    try:
        scs.layout_sound_cue(cue)
    except Exception:
        pass
    editor_lib.save_loaded_asset(cue)
    log(f"SoundCue ready: {cue_name} ({len(waves)} variations)")
    return cue


def import_all_audio():
    ensure_dir(AUDIO_PATH)

    # Remove obsolete single-variant splash SoundWave assets
    for stale in ("S_WaterSplash_Enter", "S_WaterSplash_Heavy", "S_WaterSplash_Exit"):
        delete_if_exists(f"{AUDIO_PATH}/{stale}")

    looping_names = {
        "S_PoolAmbience",
        "S_SkyPoolAmbience",
        "S_OceanWindowAmbience",
        "S_TunnelDripAmbience",
        "S_WaterWade_Loop",
        "S_RainOutdoor_Loop",
        "S_RainIndoor_Loop",
    }

    waves = {}
    for fname in sorted(os.listdir(RAW_AUDIO)):
        if not fname.lower().endswith(".wav"):
            continue
        name = os.path.splitext(fname)[0]
        waves[name] = import_wav(os.path.join(RAW_AUDIO, fname), AUDIO_PATH, name, looping=(name in looping_names))

    # Create 4 SoundAttenuation assets (preserve stereo width while sending heavily to UE5 live Reverb Submix)
    sa_footstep = create_sound_attenuation("SA_PoolFootstep", 260.0, 2000.0, 140.0, 350.0, 2200.0, 2400.0, 0.80, 0.60, 0.90)
    sa_splash = create_sound_attenuation("SA_PoolSplash", 260.0, 3000.0, 200.0, 350.0, 2200.0, 2400.0, 0.86, 0.65, 0.95)
    sa_window = create_sound_attenuation("SA_SpatialAmbience_Window", 240.0, 1450.0, 320.0, 300.0, 1500.0, 1400.0, 0.35, 0.20, 0.45)
    sa_tunnel = create_sound_attenuation("SA_SpatialAmbience_Tunnel", 280.0, 1150.0, 260.0, 300.0, 1500.0, 1800.0, 0.65, 0.40, 0.78)

    # Attach spatial attenuations directly to localized ambience SoundWaves
    _set_prop(waves["S_OceanWindowAmbience"], "attenuation_settings", sa_window)
    editor_lib.save_loaded_asset(waves["S_OceanWindowAmbience"])
    _set_prop(waves["S_TunnelDripAmbience"], "attenuation_settings", sa_tunnel)
    editor_lib.save_loaded_asset(waves["S_TunnelDripAmbience"])

    # Create 5 room-accurate ReverbEffect assets (lush glazed-tile indoor swimming-pool acoustics)
    rv_main = create_reverb_effect("RV_PoolHall_Main", 0.94, 0.95, 0.76, 0.82, 2.55, 0.74, 1.50, 0.016, 1.60, 0.030, 0.97)
    rv_tunnel = create_reverb_effect("RV_BarrelTunnel", 0.98, 0.88, 0.85, 0.86, 3.10, 0.80, 1.85, 0.010, 1.75, 0.022, 0.98)
    rv_plaster = create_reverb_effect("RV_PlasterHall", 0.84, 0.88, 0.58, 0.58, 1.65, 0.55, 1.05, 0.016, 1.20, 0.030, 0.92)
    rv_sky = create_reverb_effect("RV_SkyPool_Open", 0.45, 0.60, 0.16, 0.65, 0.55, 0.45, 0.35, 0.026, 0.25, 0.048, 0.90)
    rv_dome = create_reverb_effect("RV_PoolHall_EchoDome", 0.92, 0.94, 0.72, 0.68, 5.80, 0.58, 0.95, 0.028, 1.40, 0.055, 0.992)

    # Build 8 randomized SoundCues (tight natural pitch bounds for real CC0 water recordings)
    sc_shallow = build_randomized_sound_cue(
        "SC_WaterStep_Shallow", [waves[f"S_WaterStep_Shallow_0{i}"] for i in range(1, 9)], 0.95, 1.05, 0.92, 1.04, sa_footstep
    )
    sc_deep = build_randomized_sound_cue(
        "SC_WaterStep_Deep", [waves[f"S_WaterStep_Deep_0{i}"] for i in range(1, 9)], 0.95, 1.05, 0.92, 1.05, sa_footstep
    )
    sc_tile = build_randomized_sound_cue(
        "SC_TileStep", [waves[f"S_TileStep_0{i}"] for i in range(1, 9)], 0.95, 1.06, 0.88, 1.02, sa_footstep
    )
    sc_tile_wet = build_randomized_sound_cue(
        "SC_TileStep_Wet", [waves[f"S_TileStep_Wet_0{i}"] for i in range(1, 7)], 0.94, 1.06, 0.90, 1.04, sa_footstep
    )
    sc_tile_land = build_randomized_sound_cue(
        "SC_TileLand", [waves[f"S_TileLand_0{i}"] for i in range(1, 4)], 0.94, 1.05, 0.92, 1.05, sa_footstep
    )
    sc_splash_enter = build_randomized_sound_cue(
        "SC_WaterSplash_Enter", [waves[f"S_WaterSplash_Enter_0{i}"] for i in range(1, 5)], 0.95, 1.04, 0.92, 1.04, sa_splash
    )
    sc_splash_heavy = build_randomized_sound_cue(
        "SC_WaterSplash_Heavy", [waves[f"S_WaterSplash_Heavy_0{i}"] for i in range(1, 4)], 0.95, 1.04, 0.94, 1.05, sa_splash
    )
    sc_splash_exit = build_randomized_sound_cue(
        "SC_WaterSplash_Exit", [waves[f"S_WaterSplash_Exit_0{i}"] for i in range(1, 4)], 0.95, 1.05, 0.90, 1.04, sa_splash
    )
    sc_thunder = build_randomized_sound_cue(
        "SC_Thunder", [waves[f"S_Thunder_0{i}"] for i in range(1, 4)], 0.90, 1.08, 0.88, 1.04
    )

    return {
        "ambience": waves["S_PoolAmbience"],
        "sky_ambience": waves["S_SkyPoolAmbience"],
        "ocean_window": waves["S_OceanWindowAmbience"],
        "tunnel_drip": waves["S_TunnelDripAmbience"],
        "wade_loop": waves["S_WaterWade_Loop"],
        "rain_outdoor": waves["S_RainOutdoor_Loop"],
        "rain_indoor": waves["S_RainIndoor_Loop"],
        "thunder": sc_thunder,
        "step_shallow": sc_shallow,
        "step_deep": sc_deep,
        "step_tile": sc_tile,
        "step_tile_wet": sc_tile_wet,
        "tile_land": sc_tile_land,
        "splash_enter": sc_splash_enter,
        "splash_heavy": sc_splash_heavy,
        "splash_exit": sc_splash_exit,
        "sa_footstep": sa_footstep,
        "sa_splash": sa_splash,
        "sa_window": sa_window,
        "sa_tunnel": sa_tunnel,
        "reverb_main": rv_main,
        "reverb_tunnel": rv_tunnel,
        "reverb_plaster": rv_plaster,
        "reverb_sky": rv_sky,
        "reverb_dome": rv_dome,
    }


def create_splash_droplet_material():
    ensure_dir(MAT_PATH)
    full_path = f"{MAT_PATH}/M_WaterSplashDroplet"
    delete_if_exists(full_path)

    factory = unreal.MaterialFactoryNew()
    m = asset_tools.create_asset("M_WaterSplashDroplet", MAT_PATH, unreal.Material, factory)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)

    def c3(r, g, b, x, y):
        n = mat_lib.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, x, y)
        n.set_editor_property("constant", unreal.LinearColor(r, g, b, 1.0))
        return n

    def c1(v, x, y):
        n = mat_lib.create_material_expression(m, unreal.MaterialExpressionConstant, x, y)
        n.set_editor_property("r", float(v))
        return n

    mat_lib.connect_material_property(c3(0.78, 0.94, 0.98, -320, -180), "", unreal.MaterialProperty.MP_BASE_COLOR)
    mat_lib.connect_material_property(c1(0.05, -320, -60), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mat_lib.connect_material_property(c1(0.88, -320, 40), "", unreal.MaterialProperty.MP_SPECULAR)
    # Bright crisp spray glint so droplets sparkle clearly against darker Poolrooms water
    mat_lib.connect_material_property(c3(0.38, 0.58, 0.66, -320, 140), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    fresnel = mat_lib.create_material_expression(m, unreal.MaterialExpressionFresnel, -420, 300)
    fresnel.set_editor_property("exponent", 2.0)
    fresnel.set_editor_property("base_reflect_fraction", 0.35)
    op_lerp = mat_lib.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -180, 300)
    op_lerp.set_editor_property("const_a", 0.55)
    op_lerp.set_editor_property("const_b", 0.95)
    mat_lib.connect_material_expressions(fresnel, "", op_lerp, "Alpha")
    mat_lib.connect_material_property(op_lerp, "", unreal.MaterialProperty.MP_OPACITY)

    mat_lib.recompile_material(m)
    editor_lib.save_loaded_asset(m)
    log(f"Material ready: {full_path}")
    return m


# ---------------- Blueprint Graph Builder Helpers ----------------
class GraphBuilder:
    def __init__(self, bp, graph):
        self.bp = bp
        self.graph = graph

    def node(self, ref, x, y):
        n = bpt.create_node(self.graph, ref, unreal.IntPoint(int(x), int(y)))
        if n is None:
            raise RuntimeError(f"Failed to create BP node '{ref}' in {self.graph.get_name()}")
        return n

    def event(self, name, x, y):
        n = bpt.add_event(self.bp, name, unreal.IntPoint(int(x), int(y)))
        if n is None:
            raise RuntimeError(f"Failed to create BP event '{name}'")
        return n

    def pin_in(self, node, name=None):
        if name is not None:
            p = bel.find_input_pin(node, name)
            if p and p.is_valid():
                return p
            for cand in bel.list_input_pins(node):
                if str(pin_lib.get_pin_name(cand)).lower() == name.lower():
                    return cand
            avail = [str(pin_lib.get_pin_name(c)) for c in bel.list_input_pins(node)]
            raise KeyError(f"Input pin '{name}' not found on {bel.get_node_title(node)}. Available: {avail}")
        p = bel.find_execute_pin(node)
        if p and p.is_valid():
            return p
        avail = [str(pin_lib.get_pin_name(c)) for c in bel.list_input_pins(node)]
        raise KeyError(f"Exec input pin not found on {bel.get_node_title(node)}. Available: {avail}")

    def pin_out(self, node, name=None):
        outs = bel.list_output_pins(node)
        if name is not None:
            p = bel.find_output_pin(node, name)
            if p and p.is_valid():
                return p
            for cand in outs:
                if str(pin_lib.get_pin_name(cand)).lower() == name.lower():
                    return cand
            avail = [str(pin_lib.get_pin_name(c)) for c in outs]
            raise KeyError(f"Output pin '{name}' not found on {bel.get_node_title(node)}. Available: {avail}")
        for cand in outs:
            if str(pin_lib.get_pin_name(cand)).lower() == "then":
                return cand
        p = bel.find_result_pin(node)
        if p and p.is_valid():
            return p
        if outs:
            return outs[0]
        raise KeyError(f"Default output pin not found on {bel.get_node_title(node)}.")

    def link(self, src_node, src_pin_name, dst_node, dst_pin_name):
        p_out = self.pin_out(src_node, src_pin_name)
        p_in = self.pin_in(dst_node, dst_pin_name)
        ok = pin_lib.try_create_connection(p_out, p_in)
        if not ok:
            raise RuntimeError(
                f"Failed to connect {bel.get_node_title(src_node)}.{pin_lib.get_pin_name(p_out)} -> "
                f"{bel.get_node_title(dst_node)}.{pin_lib.get_pin_name(p_in)}"
            )
        return dst_node

    def flow(self, *nodes):
        for a, b in zip(nodes, nodes[1:]):
            self.link(a, None, b, None)
        return nodes[-1]

    def set_val(self, node, pin_name, val):
        p = self.pin_in(node, pin_name)
        pin_lib.set_pin_value(p, str(val))
        return node

    def get_var(self, var_name, x, y, prefix="self"):
        return self.node(f"{prefix}.{var_name}", x, y)

    def set_var(self, var_name, x, y, prefix="self"):
        return self.node(f"set {prefix}.{var_name}", x, y)

    def math_op(self, ref, a, b, x, y):
        n = self.node(ref, x, y)
        in_pins = bel.list_input_pins(n)
        pa, pb = in_pins[0], in_pins[1]
        if isinstance(a, tuple):
            pin_lib.try_create_connection(self.pin_out(a[0], a[1]), pa)
        if isinstance(b, tuple):
            pin_lib.try_create_connection(self.pin_out(b[0], b[1]), pb)
        if not isinstance(a, tuple) and a is not None:
            pin_lib.set_pin_value(pa, str(a))
        if not isinstance(b, tuple) and b is not None:
            pin_lib.set_pin_value(pb, str(b))
        return n


def add_var(bp, name, type_name, default=None, category="Water", editable=False):
    opts = unreal.BlueprintAddVariableOptions()
    opts.set_editor_property("category", category)
    if default is not None:
        opts.set_editor_property("default_value", str(default))
    bpt.add_variable(bp, name, type_name, opts)
    if editable:
        bel.set_blueprint_variable_instance_editable(bp, name, True)


def compile_and_save_bp(bp):
    msgs = bpt.compile_blueprint(bp, False)
    errors = [m for m in msgs if str(m).startswith("Error:")]
    for m in msgs:
        log(f"  Compile [{bp.get_name()}]: {m}")
    if errors:
        raise RuntimeError(f"Blueprint {bp.get_name()} failed compile: {errors}")
    editor_lib.save_loaded_asset(bp)
    log(f"Blueprint compiled & saved: {bp.get_path_name()}")


def _get_fn_entry_and_return(graph):
    entry = None
    ret = None
    for n in unreal.BlueprintGraphEditor.get_graph_editor(graph).list_all_nodes():
        cls = n.get_class().get_name()
        if "FunctionEntry" in cls:
            entry = n
        elif "FunctionResult" in cls:
            ret = n
    if entry is None:
        raise RuntimeError(f"No FunctionEntry in {graph.get_name()}")
    return entry, ret


def _add_sphere_component_to_bp(bp, mat, comp_name, scale_xyz, simulate_physics=False, make_root=False):
    sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
    sd_lib = unreal.SubobjectDataBlueprintFunctionLibrary
    handles = sds.k2_gather_subobject_data_for_blueprint(bp)
    root_handle = handles[0]

    params = unreal.AddNewSubobjectParams()
    params.set_editor_property("parent_handle", root_handle)
    params.set_editor_property("new_class", unreal.StaticMeshComponent)
    params.set_editor_property("blueprint_context", bp)
    new_handle, fail_reason = sds.add_new_subobject(params)
    if not sd_lib.is_handle_valid(new_handle):
        raise RuntimeError(f"Failed to add StaticMeshComponent to {bp.get_name()}: {fail_reason}")

    data = sd_lib.get_data(new_handle)
    comp = sd_lib.get_object_for_blueprint(data, bp)
    sphere_mesh = editor_lib.load_asset("/Engine/BasicShapes/Sphere")
    comp.set_static_mesh(sphere_mesh)
    comp.set_material(0, mat)
    comp.set_editor_property("relative_scale3d", unreal.Vector(*scale_xyz))

    if simulate_physics:
        comp.set_cast_shadow(True)
        comp.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)
        comp.set_collision_profile_name(unreal.Name("PhysicsActor"))
        comp.set_simulate_physics(True)
        comp.set_enable_gravity(True)
        comp.set_linear_damping(1.15)
        comp.set_angular_damping(1.6)
        comp.set_mass_override_in_kg(unreal.Name("None"), 2.4, True)
    else:
        comp.set_cast_shadow(False)
        comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)

    try:
        sds.rename_subobject(new_handle, unreal.Text(comp_name))
    except Exception:
        pass

    if make_root:
        try:
            sds.make_new_scene_root(root_handle, new_handle, bp)
        except Exception as e:
            log(f"  Note make_new_scene_root on {bp.get_name()}: {e}")

    log(f"Attached {comp_name} sphere to {bp.get_name()} (physics={simulate_physics}, root={make_root})")


# ---------------- Blueprint 1: BP_WaterSplash ----------------
def create_bp_water_splash(droplet_mat):
    ensure_dir(BP_PATH)
    full_path = f"{BP_PATH}/BP_WaterSplash"
    delete_if_exists(full_path)

    bp = bpt.create(BP_PATH, "BP_WaterSplash", unreal.Actor)
    if bp is None:
        raise RuntimeError("Failed to create BP_WaterSplash")

    _add_sphere_component_to_bp(bp, droplet_mat, "DropletMesh", (0.065, 0.065, 0.065), simulate_physics=False)

    add_var(bp, "Velocity", "Vector", "(X=0.0,Y=0.0,Z=0.0)", "Splash")
    add_var(bp, "BaseScale", "Float", "0.065", "Splash")
    add_var(bp, "Age", "Float", "0.0", "Splash")
    add_var(bp, "MaxLife", "Float", "0.72", "Splash")
    add_var(bp, "WaterZ", "Float", "42.0", "Splash")

    bpt.compile_blueprint(bp, False)

    ev_graph = bel.find_event_graph(bp)
    gb = GraphBuilder(bp, ev_graph)

    ev_bp = gb.event("ReceiveBeginPlay", 0, -260)
    set_ls = gb.node("Actor.SetLifeSpan", 280, -260)
    gb.set_val(set_ls, "InLifespan", "0.95")
    gb.flow(ev_bp, set_ls)

    ev_tk = gb.event("ReceiveTick", 0, 0)
    g_age = gb.get_var("Age", 40, 140)
    add_age = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_age, "Age"), (ev_tk, "DeltaSeconds"), 220, 140)
    s_age = gb.set_var("Age", 420, 0)
    gb.link(add_age, None, s_age, "Age")

    mul_g = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (ev_tk, "DeltaSeconds"), -980.0, 220, 280)
    mk_g = gb.node("KismetMathLibrary.MakeVector", 420, 280)
    gb.link(mul_g, None, mk_g, "Z")
    g_vel = gb.get_var("Velocity", 420, 410)
    add_vel = gb.math_op("KismetMathLibrary.Add_VectorVector", (g_vel, "Velocity"), (mk_g, None), 620, 310)
    s_vel = gb.set_var("Velocity", 740, 0)
    gb.link(add_vel, None, s_vel, "Velocity")

    get_loc = gb.node("Actor.K2_GetActorLocation", 620, 480)
    mul_vdt = gb.math_op("KismetMathLibrary.Multiply_VectorFloat", (s_vel, "Output_Get"), (ev_tk, "DeltaSeconds"), 860, 360)
    new_loc = gb.math_op("KismetMathLibrary.Add_VectorVector", (get_loc, None), (mul_vdt, None), 1080, 420)
    set_loc = gb.node("Actor.K2_SetActorLocation", 1040, 0)
    gb.link(new_loc, None, set_loc, "NewLocation")
    gb.set_val(set_loc, "bSweep", "false")
    gb.set_val(set_loc, "bTeleport", "true")

    g_maxlife = gb.get_var("MaxLife", 1040, 220)
    g_bscale = gb.get_var("BaseScale", 1220, 310)
    div_life = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (s_age, "Output_Get"), (g_maxlife, "MaxLife"), 1220, 180)
    sub_life = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", 1.0, (div_life, None), 1400, 180)
    cl_life = gb.node("KismetMathLibrary.FClamp", 1560, 180)
    gb.link(sub_life, None, cl_life, "Value")
    gb.set_val(cl_life, "Min", "0.05")
    gb.set_val(cl_life, "Max", "1.0")
    sc_xy = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_bscale, "BaseScale"), (cl_life, None), 1740, 230)
    sc_z = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sc_xy, None), 1.30, 1900, 280)
    mk_sc = gb.node("KismetMathLibrary.MakeVector", 2060, 230)
    gb.link(sc_xy, None, mk_sc, "X")
    gb.link(sc_xy, None, mk_sc, "Y")
    gb.link(sc_z, None, mk_sc, "Z")
    set_sc = gb.node("Actor.SetActorScale3D", 1420, 0)
    gb.link(mk_sc, None, set_sc, "NewScale3D")

    brk_loc = gb.node("KismetMathLibrary.BreakVector", 1320, 480)
    gb.link(new_loc, None, brk_loc, "InVec")
    g_wz = gb.get_var("WaterZ", 1320, 610)
    wz_low = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_wz, "WaterZ"), 6.0, 1500, 560)
    cond_z = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (brk_loc, "Z"), (wz_low, None), 1680, 510)
    cond_age = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (s_age, "Output_Get"), (g_maxlife, "MaxLife"), 1680, 400)
    cond_or = gb.math_op("KismetMathLibrary.BooleanOR", (cond_age, None), (cond_z, None), 1860, 450)
    br_kill = gb.node("|IfThenElse", 1840, 0)
    gb.link(cond_or, None, br_kill, "Condition")
    destroy = gb.node("Actor.K2_DestroyActor", 2120, 0)

    gb.flow(ev_tk, s_age, s_vel, set_loc, set_sc, br_kill)
    gb.link(br_kill, "then", destroy, None)

    compile_and_save_bp(bp)
    return bp


# ---------------- Blueprint 2: BP_FloatingBuoy (Archimedes Buoyancy + Wake Push + Ripple Trail) ----------------
def create_bp_floating_buoy(buoy_mat, bp_water_ctrl=None):
    ensure_dir(BP_PATH)
    full_path = f"{BP_PATH}/BP_FloatingBuoy"
    delete_if_exists(full_path)

    bp = bpt.create(BP_PATH, "BP_FloatingBuoy", unreal.Actor)
    if bp is None:
        raise RuntimeError("Failed to create BP_FloatingBuoy")

    _add_sphere_component_to_bp(bp, buoy_mat, "BuoyMesh", (0.42, 0.42, 0.42), simulate_physics=True, make_root=True)
    add_var(bp, "WaterZ", "Float", "42.0", "Buoyancy", editable=True)
    add_var(bp, "FloatPhase", "Float", "0.0", "Buoyancy", editable=True)
    add_var(bp, "RippleCooldown", "Float", "0.0", "Buoyancy")
    wc_type = f"{BP_PATH}/BP_PoolWaterController Object Reference" if bp_water_ctrl else "Actor Object Reference"
    add_var(bp, "WaterCtrl", wc_type, None, "Buoyancy", editable=True)

    bpt.compile_blueprint(bp, False)

    ev_graph = bel.find_event_graph(bp)
    gb = GraphBuilder(bp, ev_graph)
    ev_tk = gb.event("ReceiveTick", 0, 0)
    dt = (ev_tk, "DeltaSeconds")

    g_mesh = gb.get_var("BuoyMesh", 0, 160)
    g_wz = gb.get_var("WaterZ", 0, 260)
    g_ph = gb.get_var("FloatPhase", 0, 340)

    gt_sec = gb.node("GameplayStatics.GetTimeSeconds", 0, 420)
    mul_t = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (gt_sec, None), 1.9, 220, 420)
    add_ph = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (mul_t, None), (g_ph, "FloatPhase"), 380, 380)
    sin_w = gb.node("KismetMathLibrary.Sin", 540, 380)
    gb.link(add_ph, None, sin_w, "A")
    wave_off = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sin_w, None), 1.6, 700, 380)
    wave_z = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_wz, "WaterZ"), (wave_off, None), 860, 280)

    comp_loc = gb.node("SceneComponent.K2_GetComponentLocation", 220, 160)
    gb.link(g_mesh, "BuoyMesh", comp_loc, "self")
    brk_loc = gb.node("KismetMathLibrary.BreakVector", 480, 160)
    gb.link(comp_loc, None, brk_loc, "InVec")
    bot_z = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (brk_loc, "Z"), 21.0, 680, 160)
    sub_depth = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (wave_z, None), (bot_z, None), 1020, 200)
    cl_d = gb.node("KismetMathLibrary.FClamp", 1200, 200)
    gb.link(sub_depth, None, cl_d, "Value")
    gb.set_val(cl_d, "Min", "0.0")
    gb.set_val(cl_d, "Max", "42.0")
    sub_frac = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (cl_d, None), 42.0, 1380, 200)
    up_accel = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sub_frac, None), 1780.0, 1560, 200)
    mk_f = gb.node("KismetMathLibrary.MakeVector", 1740, 200)
    gb.link(up_accel, None, mk_f, "Z")

    add_f = gb.node("PrimitiveComponent.AddForce", 1960, 0)
    gb.link(g_mesh, "BuoyMesh", add_f, "self")
    gb.link(mk_f, None, add_f, "Force")
    gb.set_val(add_f, "bAccelChange", "true")

    # Smooth player wake push + trailing water ripple emission
    g_rcd = gb.get_var("RippleCooldown", 2000, 260)
    rcd_sub = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_rcd, "RippleCooldown"), dt, 2180, 260)
    rcd_cl = gb.math_op("KismetMathLibrary.FMax", (rcd_sub, None), 0.0, 2360, 260)
    s_rcd = gb.set_var("RippleCooldown", 2240, 0)
    gb.link(rcd_cl, None, s_rcd, "RippleCooldown")

    get_pc = gb.node("GameplayStatics.GetPlayerCharacter", 2240, 420)
    gb.set_val(get_pc, "PlayerIndex", "0")
    iv_pc = gb.node("KismetSystemLibrary.IsValid", 2460, 420)
    gb.link(get_pc, "ReturnValue", iv_pc, "Object")
    br_pc = gb.node("|IfThenElse", 2500, 0)
    gb.link(iv_pc, None, br_pc, "Condition")

    p_loc = gb.node("Actor.K2_GetActorLocation", 2500, 560)
    gb.link(get_pc, "ReturnValue", p_loc, "self")
    brk_pl = gb.node("KismetMathLibrary.BreakVector", 2720, 560)
    gb.link(p_loc, None, brk_pl, "InVec")
    p_vel = gb.node("Actor.GetVelocity", 2500, 660)
    gb.link(get_pc, "ReturnValue", p_vel, "self")
    p_spd = gb.node("KismetMathLibrary.VSizeXY", 2720, 660)
    gb.link(p_vel, None, p_spd, "A")

    dx = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (brk_loc, "X"), (brk_pl, "X"), 2920, 480)
    dy = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (brk_loc, "Y"), (brk_pl, "Y"), 2920, 560)
    dz = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (brk_loc, "Z"), (brk_pl, "Z"), 2920, 640)
    adz = gb.node("KismetMathLibrary.Abs", 3100, 640)
    gb.link(dz, None, adz, "A")
    mk_dxy = gb.node("KismetMathLibrary.MakeVector", 3100, 520)
    gb.link(dx, None, mk_dxy, "X")
    gb.link(dy, None, mk_dxy, "Y")
    d_xy = gb.node("KismetMathLibrary.VSizeXY", 3280, 520)
    gb.link(mk_dxy, None, d_xy, "A")

    near_a = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (d_xy, None), 120.0, 3460, 460)
    near_b = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (d_xy, None), 1.0, 3460, 520)
    near_z = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (adz, None), 160.0, 3460, 580)
    p_mov = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (p_spd, None), 35.0, 3460, 640)
    p_ab = gb.math_op("KismetMathLibrary.BooleanAND", (near_a, None), (near_b, None), 3640, 490)
    p_zc = gb.math_op("KismetMathLibrary.BooleanAND", (near_z, None), (p_mov, None), 3640, 600)
    push_ok = gb.math_op("KismetMathLibrary.BooleanAND", (p_ab, None), (p_zc, None), 3800, 540)

    br_push = gb.node("|IfThenElse", 2780, 0)
    gb.link(push_ok, None, br_push, "Condition")
    safe_d = gb.math_op("KismetMathLibrary.FMax", (d_xy, None), 1.0, 3460, 740)
    nx = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (dx, None), (safe_d, None), 3640, 740)
    ny = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (dy, None), (safe_d, None), 3640, 820)
    fx = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (nx, None), 680.0, 3820, 740)
    fy = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (ny, None), 680.0, 3820, 820)
    mk_pf = gb.node("KismetMathLibrary.MakeVector", 4000, 760)
    gb.link(fx, None, mk_pf, "X")
    gb.link(fy, None, mk_pf, "Y")
    add_pf = gb.node("PrimitiveComponent.AddForce", 3060, -140)
    gb.link(g_mesh, "BuoyMesh", add_pf, "self")
    gb.link(mk_pf, None, add_pf, "Force")
    gb.set_val(add_pf, "bAccelChange", "true")

    # Emit ripple if moving fast enough on the player's floor & within 1500 cm
    gb.flow(ev_tk, add_f, s_rcd, br_pc)
    gb.link(br_pc, "then", br_push, None)
    gb.link(br_push, "then", add_pf, None)

    if bp_water_ctrl is not None:
        g_wc = gb.get_var("WaterCtrl", 3360, 260)
        iv_wc = gb.node("KismetSystemLibrary.IsValid", 3560, 260)
        gb.link(g_wc, "WaterCtrl", iv_wc, "Object")
        b_lin = gb.node("Actor.GetVelocity", 3360, 340)
        b_spd = gb.node("KismetMathLibrary.VSizeXY", 3600, 340)
        gb.link(b_lin, "ReturnValue", b_spd, "A")
        b_fast = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (b_spd, None), 48.0, 3780, 340)
        cd_ok = gb.math_op("KismetMathLibrary.LessEqual_DoubleDouble", (s_rcd, "Output_Get"), 0.001, 3780, 260)
        in_rng = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (d_xy, None), 1500.0, 3780, 180)
        wd_z = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_wz, "WaterZ"), (brk_pl, "Z"), 3780, 100)
        awd_z = gb.node("KismetMathLibrary.Abs", 3940, 100)
        gb.link(wd_z, None, awd_z, "A")
        same_fl = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (awd_z, None), 250.0, 4100, 100)
        r_a = gb.math_op("KismetMathLibrary.BooleanAND", (iv_wc, None), (b_fast, None), 3960, 300)
        r_b = gb.math_op("KismetMathLibrary.BooleanAND", (cd_ok, None), (in_rng, None), 3960, 200)
        r_c = gb.math_op("KismetMathLibrary.BooleanAND", (r_a, None), (r_b, None), 4140, 250)
        r_ok = gb.math_op("KismetMathLibrary.BooleanAND", (r_c, None), (same_fl, None), 4300, 200)

        br_rip = gb.node("|IfThenElse", 3420, 0)
        gb.link(add_pf, None, br_rip, None)
        gb.link(br_push, "else", br_rip, None)
        gb.link(r_ok, None, br_rip, "Condition")

        emit_b = gb.node(f"{BP_PATH}/BP_PoolWaterController.EmitRipple", 3720, -40)
        gb.link(g_wc, "WaterCtrl", emit_b, "self")
        gb.link(brk_loc, "X", emit_b, "X")
        gb.link(brk_loc, "Y", emit_b, "Y")
        gb.set_val(emit_b, "Strength", "0.62")
        s_rcd2 = gb.set_var("RippleCooldown", 4020, -40)
        gb.set_val(s_rcd2, "RippleCooldown", "0.48")
        gb.link(br_rip, "then", emit_b, None)
        gb.flow(emit_b, s_rcd2)

    compile_and_save_bp(bp)
    return bp


# ---------------- Blueprint 2b: BP_CeilingDrip (Ambient Ceiling Droplets + Ripple) ----------------
def create_bp_ceiling_drip(droplet_mat, audio_map, bp_water_ctrl):
    ensure_dir(BP_PATH)
    full_path = f"{BP_PATH}/BP_CeilingDrip"
    delete_if_exists(full_path)

    bp = bpt.create(BP_PATH, "BP_CeilingDrip", unreal.Actor)
    if bp is None:
        raise RuntimeError("Failed to create BP_CeilingDrip")

    _add_sphere_component_to_bp(bp, droplet_mat, "DropletMesh", (0.032, 0.032, 0.048), simulate_physics=False)
    add_var(bp, "StartZ", "Float", "380.0", "Drip", editable=True)
    add_var(bp, "WaterZ", "Float", "42.0", "Drip", editable=True)
    add_var(bp, "DropInterval", "Float", "4.5", "Drip", editable=True)
    add_var(bp, "WaterCtrl", f"{BP_PATH}/BP_PoolWaterController Object Reference", None, "Drip", editable=True)
    add_var(bp, "DripSound", "SoundBase Object Reference", None, "Drip", editable=True)
    add_var(bp, "DripAtten", "SoundAttenuation Object Reference", None, "Drip", editable=True)
    add_var(bp, "Timer", "Float", "2.0", "DripState")
    add_var(bp, "bFalling", "Boolean", "false", "DripState")
    add_var(bp, "FallTime", "Float", "0.0", "DripState")

    bpt.compile_blueprint(bp, False)
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property("DripSound", audio_map["step_shallow"])
    cdo.set_editor_property("DripAtten", audio_map["sa_footstep"])

    ev_graph = bel.find_event_graph(bp)
    gb = GraphBuilder(bp, ev_graph)
    ev_tk = gb.event("ReceiveTick", 0, 0)
    dt = (ev_tk, "DeltaSeconds")

    g_dm = gb.get_var("DropletMesh", 0, 180)
    g_fall = gb.get_var("bFalling", 0, 260)
    g_sz = gb.get_var("StartZ", 0, 340)
    g_wz = gb.get_var("WaterZ", 0, 420)
    g_int = gb.get_var("DropInterval", 0, 500)
    act_loc = gb.node("Actor.K2_GetActorLocation", 220, 420)
    brk_al = gb.node("KismetMathLibrary.BreakVector", 420, 420)
    gb.link(act_loc, None, brk_al, "InVec")

    br_fall = gb.node("|IfThenElse", 260, 0)
    gb.link(ev_tk, "then", br_fall, None)
    gb.link(g_fall, "bFalling", br_fall, "Condition")

    # NOT falling: count down timer and hide mesh
    g_tmr = gb.get_var("Timer", 340, 220)
    tmr_sub = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_tmr, "Timer"), dt, 520, 220)
    s_tmr = gb.set_var("Timer", 560, 140)
    gb.link(tmr_sub, None, s_tmr, "Timer")
    vis_f = gb.node("SceneComponent.SetVisibility", 820, 140)
    gb.link(g_dm, "DropletMesh", vis_f, "self")
    gb.set_val(vis_f, "bNewVisibility", "false")
    tmr_go = gb.math_op("KismetMathLibrary.LessEqual_DoubleDouble", (s_tmr, "Output_Get"), 0.0, 820, 260)
    br_go = gb.node("|IfThenElse", 1080, 140)
    gb.link(tmr_go, None, br_go, "Condition")
    s_f_t = gb.set_var("bFalling", 1340, 140)
    gb.set_val(s_f_t, "bFalling", "true")
    s_ft0 = gb.set_var("FallTime", 1560, 140)
    gb.set_val(s_ft0, "FallTime", "0.0")
    vis_t = gb.node("SceneComponent.SetVisibility", 1780, 140)
    gb.link(g_dm, "DropletMesh", vis_t, "self")
    gb.set_val(vis_t, "bNewVisibility", "true")
    mk_top = gb.node("KismetMathLibrary.MakeVector", 1780, 320)
    gb.link(brk_al, "X", mk_top, "X")
    gb.link(brk_al, "Y", mk_top, "Y")
    gb.link(g_sz, "StartZ", mk_top, "Z")
    mv_top = gb.node("Actor.K2_SetActorLocation", 2040, 140)
    gb.link(mk_top, None, mv_top, "NewLocation")
    gb.set_val(mv_top, "bSweep", "false")
    gb.set_val(mv_top, "bTeleport", "true")
    gb.link(br_fall, "else", s_tmr, None)
    gb.flow(s_tmr, vis_f, br_go)
    gb.link(br_go, "then", s_f_t, None)
    gb.flow(s_f_t, s_ft0, vis_t, mv_top)

    # Falling: advance gravity parabola z = StartZ - 490 * t^2
    g_ft = gb.get_var("FallTime", 340, -180)
    ft_add = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_ft, "FallTime"), dt, 520, -180)
    s_ft = gb.set_var("FallTime", 560, -80)
    gb.link(ft_add, None, s_ft, "FallTime")
    ft2 = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (s_ft, "Output_Get"), (s_ft, "Output_Get"), 740, -220)
    dz_f = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (ft2, None), 490.0, 900, -220)
    cur_z = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_sz, "StartZ"), (dz_f, None), 1060, -220)
    mk_cur = gb.node("KismetMathLibrary.MakeVector", 1060, -320)
    gb.link(brk_al, "X", mk_cur, "X")
    gb.link(brk_al, "Y", mk_cur, "Y")
    gb.link(cur_z, None, mk_cur, "Z")
    mv_cur = gb.node("Actor.K2_SetActorLocation", 840, -80)
    gb.link(mk_cur, None, mv_cur, "NewLocation")
    gb.set_val(mv_cur, "bSweep", "false")
    gb.set_val(mv_cur, "bTeleport", "true")

    hit_w = gb.math_op("KismetMathLibrary.LessEqual_DoubleDouble", (cur_z, None), (g_wz, "WaterZ"), 1240, -220)
    br_hit = gb.node("|IfThenElse", 1120, -80)
    gb.link(hit_w, None, br_hit, "Condition")

    s_f_f = gb.set_var("bFalling", 1380, -80)
    gb.set_val(s_f_f, "bFalling", "false")
    vis_h = gb.node("SceneComponent.SetVisibility", 1600, -80)
    gb.link(g_dm, "DropletMesh", vis_h, "self")
    gb.set_val(vis_h, "bNewVisibility", "false")
    i_min = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_int, "DropInterval"), 0.72, 1600, -240)
    i_max = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_int, "DropInterval"), 1.35, 1600, -320)
    r_tmr = gb.node("KismetMathLibrary.RandomFloatInRange", 1780, -280)
    gb.link(i_min, None, r_tmr, "Min")
    gb.link(i_max, None, r_tmr, "Max")
    s_tmr_r = gb.set_var("Timer", 1860, -80)
    gb.link(r_tmr, None, s_tmr_r, "Timer")

    mk_hit = gb.node("KismetMathLibrary.MakeVector", 1860, -200)
    gb.link(brk_al, "X", mk_hit, "X")
    gb.link(brk_al, "Y", mk_hit, "Y")
    gb.link(g_wz, "WaterZ", mk_hit, "Z")
    g_ds = gb.get_var("DripSound", 2040, -260)
    g_da = gb.get_var("DripAtten", 2040, -340)
    r_pt = gb.node("KismetMathLibrary.RandomFloatInRange", 2040, -420)
    gb.set_val(r_pt, "Min", "1.55")
    gb.set_val(r_pt, "Max", "1.85")
    ps_drip = gb.node("GameplayStatics.PlaySoundAtLocation", 2140, -80)
    gb.link(g_ds, "DripSound", ps_drip, "Sound")
    gb.link(g_da, "DripAtten", ps_drip, "AttenuationSettings")
    gb.link(mk_hit, None, ps_drip, "Location")
    gb.set_val(ps_drip, "VolumeMultiplier", "0.18")
    gb.link(r_pt, None, ps_drip, "PitchMultiplier")

    # Emit ripple only if player is nearby on same floor
    g_wc = gb.get_var("WaterCtrl", 2420, -240)
    iv_wc = gb.node("KismetSystemLibrary.IsValid", 2620, -240)
    gb.link(g_wc, "WaterCtrl", iv_wc, "Object")
    get_pc = gb.node("GameplayStatics.GetPlayerCharacter", 2420, -340)
    gb.set_val(get_pc, "PlayerIndex", "0")
    iv_pc = gb.node("KismetSystemLibrary.IsValid", 2620, -340)
    gb.link(get_pc, "ReturnValue", iv_pc, "Object")
    pl_l = gb.node("Actor.K2_GetActorLocation", 2620, -440)
    gb.link(get_pc, "ReturnValue", pl_l, "self")
    sub_pl = gb.math_op("KismetMathLibrary.Subtract_VectorVector", (pl_l, None), (mk_hit, None), 2840, -440)
    dist_xy = gb.node("KismetMathLibrary.VSizeXY", 3020, -440)
    gb.link(sub_pl, None, dist_xy, "A")
    brk_sp = gb.node("KismetMathLibrary.BreakVector", 3020, -360)
    gb.link(sub_pl, None, brk_sp, "InVec")
    adz_p = gb.node("KismetMathLibrary.Abs", 3180, -360)
    gb.link(brk_sp, "Z", adz_p, "A")
    ok_d = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (dist_xy, None), 1600.0, 3220, -440)
    ok_z = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (adz_p, None), 250.0, 3360, -360)
    ok_1 = gb.math_op("KismetMathLibrary.BooleanAND", (iv_wc, None), (iv_pc, None), 2820, -280)
    ok_2 = gb.math_op("KismetMathLibrary.BooleanAND", (ok_d, None), (ok_z, None), 3520, -400)
    ok_rip = gb.math_op("KismetMathLibrary.BooleanAND", (ok_1, None), (ok_2, None), 3680, -300)
    br_rip = gb.node("|IfThenElse", 2460, -80)
    gb.link(ok_rip, None, br_rip, "Condition")
    emit_d = gb.node(f"{BP_PATH}/BP_PoolWaterController.EmitRipple", 2740, -80)
    gb.link(g_wc, "WaterCtrl", emit_d, "self")
    gb.link(brk_al, "X", emit_d, "X")
    gb.link(brk_al, "Y", emit_d, "Y")
    gb.set_val(emit_d, "Strength", "0.52")

    gb.link(br_fall, "then", s_ft, None)
    gb.flow(s_ft, mv_cur, br_hit)
    gb.link(br_hit, "then", s_f_f, None)
    gb.flow(s_f_f, vis_h, s_tmr_r, ps_drip, br_rip)
    gb.link(br_rip, "then", emit_d, None)

    compile_and_save_bp(bp)
    return bp


# ---------------- Blueprint 3: BP_PoolWaterController ----------------
WATER_SLOTS = [
    ("WaterActorMain", "WaterMID_Main"),
    ("WaterActorRoom2", "WaterMID_Room2"),
    ("WaterActorRoom3A", "WaterMID_Room3A"),
    ("WaterActorRoom3B", "WaterMID_Room3B"),
    ("WaterActorRoom4", "WaterMID_Room4"),
    ("WaterActorRoom5", "WaterMID_Room5"),
    ("WaterActorSouth", "WaterMID_South"),
    ("WaterActorRoom7", "WaterMID_Room7"),
]


def create_bp_water_controller(audio_map, bp_splash):
    ensure_dir(BP_PATH)
    full_path = f"{BP_PATH}/BP_PoolWaterController"
    delete_if_exists(full_path)

    bp = bpt.create(BP_PATH, "BP_PoolWaterController", unreal.Actor)
    if bp is None:
        raise RuntimeError("Failed to create BP_PoolWaterController")

    # State & component refs
    add_var(bp, "PlayerChar", "Character Object Reference", None, "WaterState")
    add_var(bp, "PlayerCtrl", "PlayerController Object Reference", None, "WaterState")
    add_var(bp, "MoveComp", "CharacterMovementComponent Object Reference", None, "WaterState")
    add_var(bp, "CamComp", "CameraComponent Object Reference", None, "WaterState")
    add_var(bp, "bCameraBobEnabled", "Boolean", "true", "Settings", editable=True)
    add_var(bp, "bMenuOpen", "Boolean", "false", "Settings", editable=True)
    add_var(bp, "CurrentCrouchZ", "Float", "0.0", "WaterState")
    add_var(bp, "WadeAudioComp", "AudioComponent Object Reference", None, "WaterState")
    add_var(bp, "IndoorAmbComp", "AudioComponent Object Reference", None, "WaterState")
    add_var(bp, "SkyAmbComp", "AudioComponent Object Reference", None, "WaterState")
    for _, mid_var in WATER_SLOTS:
        add_var(bp, mid_var, "MaterialInstanceDynamic Object Reference", None, "WaterState")
    add_var(bp, "bInitialized", "Boolean", "false", "WaterState")
    add_var(bp, "BaseCamY", "Float", "0.0", "WaterState")
    add_var(bp, "BaseCamZ", "Float", "64.0", "WaterState")
    add_var(bp, "SimTime", "Float", "0.0", "WaterState")
    add_var(bp, "StepDistance", "Float", "0.0", "WaterState")
    add_var(bp, "StepSide", "Float", "1.0", "WaterState")
    add_var(bp, "RippleSlot", "Integer", "0", "WaterState")
    add_var(bp, "WakeAlpha", "Float", "0.0", "WaterState")
    add_var(bp, "SmoothVelX", "Float", "1.0", "WaterState")
    add_var(bp, "SmoothVelY", "Float", "0.0", "WaterState")
    add_var(bp, "bWasMovingInWater", "Boolean", "false", "WaterState")
    add_var(bp, "MoveRippleCooldown", "Float", "0.0", "WaterState")
    add_var(bp, "bIsUpperFloor", "Boolean", "false", "WaterState")
    add_var(bp, "bWasInWater", "Boolean", "false", "WaterState")
    add_var(bp, "bWasFalling", "Boolean", "false", "WaterState")
    add_var(bp, "PrevVelZ", "Float", "0.0", "WaterState")
    add_var(bp, "CurrentWadeVol", "Float", "0.0", "WaterState")
    add_var(bp, "WetFeetTimer", "Float", "0.0", "WaterState")
    add_var(bp, "CurrentReverbZone", "Integer", "-1", "WaterState")
    add_var(bp, "BobPhase", "Float", "0.0", "WaterState")
    add_var(bp, "CurrentBobZ", "Float", "0.0", "WaterState")
    add_var(bp, "CurrentSwayY", "Float", "0.0", "WaterState")
    add_var(bp, "PlungeDipZ", "Float", "0.0", "WaterState")
    add_var(bp, "SpawnLocation", "Vector", None, "Respawn", editable=True)
    add_var(bp, "SpawnRotation", "Rotator", None, "Respawn", editable=True)
    add_var(bp, "FallRespawnZ", "Float", "-380.0", "Respawn", editable=True)

    # Direct scene water actor references across all 6 rooms so MIDs drive live ripples everywhere!
    for actor_var, _ in WATER_SLOTS:
        add_var(bp, actor_var, "StaticMeshActor Object Reference", None, "WaterAssets", editable=True)
    add_var(bp, "SplashActorClass", "Actor Class Reference", None, "WaterAssets", editable=True)

    # Audio & acoustic reverb refs
    add_var(bp, "SoundShallowStep", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundDeepStep", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundTileStep", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundTileStepWet", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundTileLand", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundSplashEnter", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundSplashHeavy", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundSplashExit", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundWadeLoop", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundIndoorAmbience", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "SoundSkyAmbience", "SoundBase Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "ReverbMain", "ReverbEffect Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "ReverbTunnel", "ReverbEffect Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "ReverbPlaster", "ReverbEffect Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "ReverbSky", "ReverbEffect Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "ReverbDome", "ReverbEffect Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "AttenFootstep", "SoundAttenuation Object Reference", None, "WaterAudio", editable=True)
    add_var(bp, "AttenSplash", "SoundAttenuation Object Reference", None, "WaterAudio", editable=True)

    # Create function graphs first
    g_set_s = bpt.add_function_graph(bp, "SetWaterScalar", None)
    bpt.add_function_param(g_set_s, "ParamName", "Name", True)
    bpt.add_function_param(g_set_s, "Value", "Float", True)

    g_set_v = bpt.add_function_graph(bp, "SetWaterVector", None)
    bpt.add_function_param(g_set_v, "ParamName", "Name", True)
    bpt.add_function_param(g_set_v, "Value", "LinearColor", True)

    g_emit = bpt.add_function_graph(bp, "EmitRipple", None)
    bpt.add_function_param(g_emit, "X", "Float", True)
    bpt.add_function_param(g_emit, "Y", "Float", True)
    bpt.add_function_param(g_emit, "Strength", "Float", True)

    g_splash = bpt.add_function_graph(bp, "SpawnSplashBurst", None)
    bpt.add_function_param(g_splash, "Origin", "Vector", True)
    bpt.add_function_param(g_splash, "Count", "Integer", True)
    bpt.add_function_param(g_splash, "SpeedScale", "Float", True)

    g_init = bpt.add_function_graph(bp, "EnsureInitialized", None)
    bpt.add_function_param(g_init, "bReady", "Boolean", False)

    # Compile once so CDO gets all variables
    bpt.compile_blueprint(bp, False)
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property("SoundShallowStep", audio_map["step_shallow"])
    cdo.set_editor_property("SoundDeepStep", audio_map["step_deep"])
    cdo.set_editor_property("SoundTileStep", audio_map["step_tile"])
    cdo.set_editor_property("SoundTileStepWet", audio_map["step_tile_wet"])
    cdo.set_editor_property("SoundTileLand", audio_map["tile_land"])
    cdo.set_editor_property("SoundSplashEnter", audio_map["splash_enter"])
    cdo.set_editor_property("SoundSplashHeavy", audio_map["splash_heavy"])
    cdo.set_editor_property("SoundSplashExit", audio_map["splash_exit"])
    cdo.set_editor_property("SoundWadeLoop", audio_map["wade_loop"])
    cdo.set_editor_property("SoundIndoorAmbience", audio_map["ambience"])
    cdo.set_editor_property("SoundSkyAmbience", audio_map["sky_ambience"])
    cdo.set_editor_property("ReverbMain", audio_map["reverb_main"])
    cdo.set_editor_property("ReverbTunnel", audio_map["reverb_tunnel"])
    cdo.set_editor_property("ReverbPlaster", audio_map["reverb_plaster"])
    cdo.set_editor_property("ReverbSky", audio_map["reverb_sky"])
    cdo.set_editor_property("ReverbDome", audio_map["reverb_dome"])
    cdo.set_editor_property("AttenFootstep", audio_map["sa_footstep"])
    cdo.set_editor_property("AttenSplash", audio_map["sa_splash"])
    cdo.set_editor_property("SplashActorClass", bp_splash.generated_class())
    cdo.set_editor_property("SpawnLocation", unreal.Vector(-440.0, 440.0, 125.0))
    cdo.set_editor_property("SpawnRotation", unreal.Rotator(roll=0.0, pitch=0.0, yaw=-45.0))

    _build_fn_set_water_param(bp, g_set_s, is_vector=False)
    _build_fn_set_water_param(bp, g_set_v, is_vector=True)
    _build_fn_emit_ripple(bp, g_emit)
    _build_fn_spawn_splash(bp, g_splash, bp_splash)
    _build_fn_ensure_init(bp, g_init)
    _build_ev_tick(bp, bel.find_event_graph(bp))

    compile_and_save_bp(bp)
    return bp


def _build_fn_set_water_param(bp, graph, is_vector):
    gb = GraphBuilder(bp, graph)
    entry, _ = _get_fn_entry_and_return(graph)
    fn_ref = "MaterialInstanceDynamic.SetVectorParameterValue" if is_vector else "MaterialInstanceDynamic.SetScalarParameterValue"

    prev_execs = [(entry, None)]
    for idx, (_, mid_var) in enumerate(WATER_SLOTS):
        bx = 160 + idx * 540
        g_m = gb.get_var(mid_var, bx, 180)
        iv = gb.node("KismetSystemLibrary.IsValid", bx + 200, 180)
        gb.link(g_m, mid_var, iv, "Object")
        br = gb.node("|IfThenElse", bx + 200, 0)
        for p_node, p_pin in prev_execs:
            gb.link(p_node, p_pin, br, None)
        gb.link(iv, None, br, "Condition")

        call = gb.node(fn_ref, bx + 420, -40)
        gb.link(g_m, mid_var, call, "self")
        gb.link(entry, "ParamName", call, "ParameterName")
        gb.link(entry, "Value", call, "Value")
        gb.link(br, "then", call, None)
        prev_execs = [(call, None), (br, "else")]


def _build_fn_emit_ripple(bp, graph):
    gb = GraphBuilder(bp, graph)
    entry, _ = _get_fn_entry_and_return(graph)

    g_time = gb.get_var("SimTime", 0, 220)
    g_up = gb.get_var("bIsUpperFloor", 0, 300)
    neg_s = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (entry, "Strength"), -1.0, 0, 380)
    sgn_s = gb.node("KismetMathLibrary.SelectFloat", 110, 320)
    gb.link(neg_s, None, sgn_s, "A")
    gb.link(entry, "Strength", sgn_s, "B")
    gb.link(g_up, "bIsUpperFloor", sgn_s, "bPickA")
    mk_col = gb.node("make LinearColor", 220, 140)
    gb.link(entry, "X", mk_col, "R")
    gb.link(entry, "Y", mk_col, "G")
    gb.link(g_time, "SimTime", mk_col, "B")
    gb.link(sgn_s, None, mk_col, "A")

    g_slot = gb.get_var("RippleSlot", 220, 340)
    sw = gb.node("|SwitchInteger", 440, 0)
    gb.link(entry, None, sw, None)
    gb.link(g_slot, "RippleSlot", sw, "Selection")

    bge = unreal.BlueprintGraphEditor.get_graph_editor(graph)
    for _ in range(10):
        bge.add_node_pin(sw)

    add1 = gb.math_op("KismetMathLibrary.Add_IntInt", (g_slot, "RippleSlot"), 1, 760, 680)
    mod10 = gb.math_op("KismetMathLibrary.Percent_IntInt", (add1, None), 10, 920, 680)
    s_slot = gb.set_var("RippleSlot", 1120, 60)
    gb.link(mod10, None, s_slot, "RippleSlot")

    for idx in range(10):
        sv = gb.node("self.SetWaterVector", 760, -420 + idx * 120)
        gb.set_val(sv, "ParamName", f"Ripple{idx}")
        gb.link(mk_col, None, sv, "Value")
        gb.link(sw, str(idx), sv, None)
        gb.link(sv, None, s_slot, None)
    gb.link(sw, "Default", s_slot, None)


def _build_fn_spawn_splash(bp, graph, bp_splash):
    gb = GraphBuilder(bp, graph)
    entry, _ = _get_fn_entry_and_return(graph)

    sub_cnt = gb.math_op("KismetMathLibrary.Subtract_IntInt", (entry, "Count"), 1, 180, 160)
    loop = gb.node("/Engine/EditorBlueprintResources/StandardMacros.ForLoop", 380, 0)
    gb.link(entry, None, loop, None)
    gb.set_val(loop, "FirstIndex", "0")
    gb.link(sub_cnt, None, loop, "LastIndex")

    # Forward-biased spawn so splash droplets visibly arc into first-person lower FOV!
    g_pc = gb.get_var("PlayerChar", 380, 260)
    fwd = gb.node("Actor.GetActorForwardVector", 580, 220)
    gb.link(g_pc, "PlayerChar", fwd, "self")
    rgt = gb.node("Actor.GetActorRightVector", 580, 320)
    gb.link(g_pc, "PlayerChar", rgt, "self")

    r_fwd = gb.node("KismetMathLibrary.RandomFloatInRange", 580, 440)
    gb.set_val(r_fwd, "Min", "26.0")
    gb.set_val(r_fwd, "Max", "58.0")
    r_side = gb.node("KismetMathLibrary.RandomFloatInRange", 580, 540)
    gb.set_val(r_side, "Min", "-38.0")
    gb.set_val(r_side, "Max", "38.0")

    off_f = gb.math_op("KismetMathLibrary.Multiply_VectorFloat", (fwd, None), (r_fwd, None), 800, 240)
    off_r = gb.math_op("KismetMathLibrary.Multiply_VectorFloat", (rgt, None), (r_side, None), 800, 360)
    off_fr = gb.math_op("KismetMathLibrary.Add_VectorVector", (off_f, None), (off_r, None), 980, 290)
    up_pad = gb.node("KismetMathLibrary.MakeVector", 980, 400)
    gb.set_val(up_pad, "Z", "5.0")
    off_tot = gb.math_op("KismetMathLibrary.Add_VectorVector", (off_fr, None), (up_pad, None), 1140, 320)
    sp_loc = gb.math_op("KismetMathLibrary.Add_VectorVector", (entry, "Origin"), (off_tot, None), 1300, 260)

    mk_tf = gb.node("KismetMathLibrary.MakeTransform", 1480, 220)
    gb.link(sp_loc, None, mk_tf, "Location")

    spawn = gb.node("|SpawnActorFromClass", 1700, 0)
    gb.link(loop, "LoopBody", spawn, None)
    gb.set_val(spawn, "Class", bp_splash.generated_class().get_path_name())
    gb.link(mk_tf, None, spawn, "SpawnTransform")
    gb.set_val(spawn, "CollisionHandlingOverride", "AlwaysSpawn")

    # Launch velocity: outward + forward bias + energetic upward arc (135..235 * SpeedScale)
    ang = gb.node("KismetMathLibrary.RandomFloatInRange", 1140, 560)
    gb.set_val(ang, "Min", "0.0")
    gb.set_val(ang, "Max", "360.0")
    cos_a = gb.node("KismetMathLibrary.DegCos", 1320, 520)
    sin_a = gb.node("KismetMathLibrary.DegSin", 1320, 610)
    gb.link(ang, None, cos_a, "A")
    gb.link(ang, None, sin_a, "A")

    hspd = gb.node("KismetMathLibrary.RandomFloatInRange", 1320, 710)
    gb.set_val(hspd, "Min", "55.0")
    gb.set_val(hspd, "Max", "130.0")
    hspd_s = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (hspd, None), (entry, "SpeedScale"), 1500, 710)
    vx = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (cos_a, None), (hspd_s, None), 1680, 560)
    vy = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sin_a, None), (hspd_s, None), 1680, 640)
    vspd = gb.node("KismetMathLibrary.RandomFloatInRange", 1500, 820)
    gb.set_val(vspd, "Min", "135.0")
    gb.set_val(vspd, "Max", "235.0")
    vz = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (vspd, None), (entry, "SpeedScale"), 1680, 820)
    mk_vel = gb.node("KismetMathLibrary.MakeVector", 1860, 640)
    gb.link(vx, None, mk_vel, "X")
    gb.link(vy, None, mk_vel, "Y")
    gb.link(vz, None, mk_vel, "Z")

    sp_bp_ref = f"{BP_PATH}/BP_WaterSplash"
    cast_sp = gb.node(f"cast {sp_bp_ref}", 2000, 0)
    gb.link(spawn, "ReturnValue", cast_sp, "Object")
    cast_out_pin = str(pin_lib.get_pin_name(bel.list_output_pins(cast_sp)[2]))

    s_vel = gb.node(f"set {sp_bp_ref}.Velocity", 2260, 0)
    gb.link(cast_sp, cast_out_pin, s_vel, "self")
    gb.link(mk_vel, None, s_vel, "Velocity")

    b_rand = gb.node("KismetMathLibrary.RandomFloatInRange", 1860, 820)
    gb.set_val(b_rand, "Min", "0.048")
    gb.set_val(b_rand, "Max", "0.095")
    cl_ss = gb.node("KismetMathLibrary.FClamp", 1860, 920)
    gb.link(entry, "SpeedScale", cl_ss, "Value")
    gb.set_val(cl_ss, "Min", "0.85")
    gb.set_val(cl_ss, "Max", "1.40")
    b_sc = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (b_rand, None), (cl_ss, None), 2080, 860)

    s_sc = gb.node(f"set {sp_bp_ref}.BaseScale", 2520, 0)
    gb.link(cast_sp, cast_out_pin, s_sc, "self")
    gb.link(b_sc, None, s_sc, "BaseScale")

    brk_org = gb.node("KismetMathLibrary.BreakVector", 2280, 840)
    gb.link(entry, "Origin", brk_org, "InVec")
    s_wz = gb.node(f"set {sp_bp_ref}.WaterZ", 2780, 0)
    gb.link(cast_sp, cast_out_pin, s_wz, "self")
    gb.link(brk_org, "Z", s_wz, "WaterZ")

    gb.flow(spawn, cast_sp, s_vel, s_sc, s_wz)


def _build_fn_ensure_init(bp, graph):
    gb = GraphBuilder(bp, graph)
    entry, ret_true = _get_fn_entry_and_return(graph)
    gb.set_val(ret_true, "bReady", "true")

    g_init = gb.get_var("bInitialized", 120, 140)
    g_char = gb.get_var("PlayerChar", 120, 220)
    iv_char = gb.node("KismetSystemLibrary.IsValid", 300, 220)
    gb.link(g_char, "PlayerChar", iv_char, "Object")
    both_ok = gb.math_op("KismetMathLibrary.BooleanAND", (g_init, "bInitialized"), (iv_char, None), 480, 170)

    br_already = gb.node("|IfThenElse", 480, 0)
    gb.link(entry, None, br_already, None)
    gb.link(both_ok, None, br_already, "Condition")
    gb.link(br_already, "then", ret_true, None)

    get_pc = gb.node("GameplayStatics.GetPlayerCharacter", 680, 220)
    gb.set_val(get_pc, "PlayerIndex", "0")
    iv_new = gb.node("KismetSystemLibrary.IsValid", 900, 220)
    gb.link(get_pc, None, iv_new, "Object")

    br_found = gb.node("|IfThenElse", 900, 40)
    gb.link(br_already, "else", br_found, None)
    gb.link(iv_new, None, br_found, "Condition")

    bge = unreal.BlueprintGraphEditor.get_graph_editor(graph)
    ret_false = bge.add_return_node()
    gb.set_val(ret_false, "bReady", "false")
    gb.link(br_found, "else", ret_false, None)

    s_char = gb.set_var("PlayerChar", 1160, 0)
    gb.link(get_pc, None, s_char, "PlayerChar")

    get_pctrl = gb.node("GameplayStatics.GetPlayerController", 1160, 260)
    gb.set_val(get_pctrl, "PlayerIndex", "0")
    s_pctrl = gb.set_var("PlayerCtrl", 1300, -140)
    gb.link(get_pctrl, "ReturnValue", s_pctrl, "PlayerCtrl")

    g_cmc = gb.node("Character.CharacterMovement", 1160, 180)
    gb.link(s_char, "Output_Get", g_cmc, "self")
    s_cmc = gb.set_var("MoveComp", 1420, 0)
    gb.link(g_cmc, "CharacterMovement", s_cmc, "MoveComp")

    get_cam = gb.node("Actor.GetComponentByClass", 1420, 220)
    gb.link(s_char, "Output_Get", get_cam, "self")
    gb.set_val(get_cam, "ComponentClass", "/Script/Engine.CameraComponent")
    cast_cam = gb.node("cast CameraComponent", 1680, 0)
    gb.link(get_cam, None, cast_cam, "Object")
    cam_out_pin = str(pin_lib.get_pin_name(bel.list_output_pins(cast_cam)[2]))

    s_cam = gb.set_var("CamComp", 1920, 0)
    gb.link(cast_cam, cam_out_pin, s_cam, "CamComp")

    g_rel = gb.node("SceneComponent.RelativeLocation", 1920, 220)
    gb.link(cast_cam, cam_out_pin, g_rel, "self")
    brk_rel = gb.node("KismetMathLibrary.BreakVector", 2140, 220)
    gb.link(g_rel, "RelativeLocation", brk_rel, "InVec")
    s_by = gb.set_var("BaseCamY", 2160, 0)
    gb.link(brk_rel, "Y", s_by, "BaseCamY")
    s_bz = gb.set_var("BaseCamZ", 2380, 0)
    gb.link(brk_rel, "Z", s_bz, "BaseCamZ")

    # Create Dynamic Material Instances on ALL 7 water planes across all 6 rooms
    prev_execs = [(s_bz, None), (cast_cam, "CastFailed")]
    base_x = 2620
    for idx, (actor_var, mid_var) in enumerate(WATER_SLOTS):
        bx = base_x + idx * 840
        g_w = gb.get_var(actor_var, bx, 240)
        iv_w = gb.node("KismetSystemLibrary.IsValid", bx + 200, 240)
        gb.link(g_w, actor_var, iv_w, "Object")
        br_w = gb.node("|IfThenElse", bx, 0)
        for p_node, p_pin in prev_execs:
            gb.link(p_node, p_pin, br_w, None)
        gb.link(iv_w, None, br_w, "Condition")
        smc = gb.node("StaticMeshActor.StaticMeshComponent", bx + 200, 140)
        gb.link(g_w, actor_var, smc, "self")
        mid = gb.node("PrimitiveComponent.CreateDynamicMaterialInstance", bx + 280, -40)
        gb.link(smc, "StaticMeshComponent", mid, "self")
        gb.set_val(mid, "ElementIndex", "0")
        s_mid = gb.set_var(mid_var, bx + 600, -40)
        gb.link(mid, "ReturnValue", s_mid, mid_var)
        gb.link(br_w, "then", mid, None)
        gb.link(mid, None, s_mid, None)
        prev_execs = [(s_mid, None), (br_w, "else")]

    # Spawn persistent wading audio loop + crossfading indoor/sky ambiences
    after_x = base_x + len(WATER_SLOTS) * 840
    g_wloop = gb.get_var("SoundWadeLoop", after_x, 260)
    sp_wade = gb.node("GameplayStatics.SpawnSound2D", after_x + 20, 0)
    gb.link(g_wloop, "SoundWadeLoop", sp_wade, "Sound")
    gb.set_val(sp_wade, "VolumeMultiplier", "0.0001")
    gb.set_val(sp_wade, "PitchMultiplier", "1.0")
    gb.set_val(sp_wade, "bAutoDestroy", "false")
    for p_node, p_pin in prev_execs:
        gb.link(p_node, p_pin, sp_wade, None)
    s_wade = gb.set_var("WadeAudioComp", after_x + 300, 0)
    gb.link(sp_wade, "ReturnValue", s_wade, "WadeAudioComp")

    g_iamb = gb.get_var("SoundIndoorAmbience", after_x + 540, 260)
    sp_iamb = gb.node("GameplayStatics.SpawnSound2D", after_x + 560, 0)
    gb.link(g_iamb, "SoundIndoorAmbience", sp_iamb, "Sound")
    gb.set_val(sp_iamb, "VolumeMultiplier", "0.24")
    gb.set_val(sp_iamb, "PitchMultiplier", "1.0")
    gb.set_val(sp_iamb, "bAutoDestroy", "false")
    s_iamb = gb.set_var("IndoorAmbComp", after_x + 840, 0)
    gb.link(sp_iamb, "ReturnValue", s_iamb, "IndoorAmbComp")

    g_samb = gb.get_var("SoundSkyAmbience", after_x + 1080, 260)
    sp_samb = gb.node("GameplayStatics.SpawnSound2D", after_x + 1100, 0)
    gb.link(g_samb, "SoundSkyAmbience", sp_samb, "Sound")
    gb.set_val(sp_samb, "VolumeMultiplier", "0.0001")
    gb.set_val(sp_samb, "PitchMultiplier", "1.0")
    gb.set_val(sp_samb, "bAutoDestroy", "false")
    s_samb = gb.set_var("SkyAmbComp", after_x + 1380, 0)
    gb.link(sp_samb, "ReturnValue", s_samb, "SkyAmbComp")

    s_init = gb.set_var("bInitialized", after_x + 1620, 0)
    gb.set_val(s_init, "bInitialized", "true")

    ret_ok = bge.add_return_node()
    gb.set_val(ret_ok, "bReady", "true")

    gb.link(br_found, "then", s_char, None)
    gb.flow(s_char, s_pctrl, s_cmc, cast_cam, s_cam, s_by, s_bz)
    gb.flow(sp_wade, s_wade, sp_iamb, s_iamb, sp_samb, s_samb, s_init, ret_ok)


def _build_ev_tick(bp, graph):
    gb = GraphBuilder(bp, graph)
    bge = unreal.BlueprintGraphEditor.get_graph_editor(graph)
    existing = bge.list_all_nodes()
    if existing:
        bge.remove_nodes(existing)

    ev_tk = gb.event("ReceiveTick", 0, 0)
    dt = (ev_tk, "DeltaSeconds")

    call_init = gb.node("self.EnsureInitialized", 240, 0)
    br_ok = gb.node("|IfThenElse", 480, 0)
    gb.link(call_init, "bReady", br_ok, "Condition")
    gb.flow(ev_tk, call_init, br_ok)

    g_st = gb.get_var("SimTime", 480, 200)
    add_st = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_st, "SimTime"), dt, 660, 200)
    s_st = gb.set_var("SimTime", 760, 0)
    gb.link(add_st, None, s_st, "SimTime")
    gb.link(br_ok, "then", s_st, None)

    g_pc = gb.get_var("PlayerChar", 760, 200)
    g_mc = gb.get_var("MoveComp", 760, 280)

    p_loc = gb.node("Actor.K2_GetActorLocation", 960, 180)
    gb.link(g_pc, "PlayerChar", p_loc, "self")
    brk_loc = gb.node("KismetMathLibrary.BreakVector", 1180, 180)
    gb.link(p_loc, None, brk_loc, "InVec")

    p_fwd = gb.node("Actor.GetActorForwardVector", 960, 480)
    gb.link(g_pc, "PlayerChar", p_fwd, "self")
    p_rgt = gb.node("Actor.GetActorRightVector", 960, 560)
    gb.link(g_pc, "PlayerChar", p_rgt, "self")

    p_vel = gb.node("Actor.GetVelocity", 960, 310)
    gb.link(g_pc, "PlayerChar", p_vel, "self")
    brk_vel = gb.node("KismetMathLibrary.BreakVector", 1180, 310)
    gb.link(p_vel, None, brk_vel, "InVec")
    h_spd = gb.node("KismetMathLibrary.VSizeXY", 1180, 410)
    gb.link(p_vel, None, h_spd, "A")

    is_fall = gb.node("NavMovementComponent.IsFalling", 960, 640)
    gb.link(g_mc, "MoveComp", is_fall, "self")
    not_fall = gb.node("KismetMathLibrary.Not_PreBool", 1180, 640)
    gb.link(is_fall, None, not_fall, "A")

    # Water depth geometry (Main Z=42, Upper SkyPool Z=554 when Z>540 & X<625 & Y<-555)
    is_upper = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (brk_loc, "Z"), 350.0, 1400, 20)
    s_upper = gb.set_var("bIsUpperFloor", 1260, -180)
    gb.link(is_upper, None, s_upper, "bIsUpperFloor")
    gt_sky_z = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (brk_loc, "Z"), 540.0, 1400, 90)
    lt_sky_x = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (brk_loc, "X"), 625.0, 1400, 160)
    lt_sky_y = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (brk_loc, "Y"), -555.0, 1400, 220)
    in_sky_xy = gb.math_op("KismetMathLibrary.BooleanAND", (lt_sky_x, None), (lt_sky_y, None), 1560, 190)
    in_sky = gb.math_op("KismetMathLibrary.BooleanAND", (gt_sky_z, None), (in_sky_xy, None), 1560, 120)
    wz = gb.node("KismetMathLibrary.SelectFloat", 1680, 120)
    gb.set_val(wz, "A", "554.0")
    gb.set_val(wz, "B", "42.0")
    gb.link(in_sky, None, wz, "bPickA")

    feet_z = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (brk_loc, "Z"), 96.0, 1400, 230)
    raw_d = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (wz, None), (feet_z, None), 1780, 180)
    cl_d = gb.node("KismetMathLibrary.FClamp", 1960, 180)
    gb.link(raw_d, None, cl_d, "Value")
    gb.set_val(cl_d, "Min", "0.0")
    gb.set_val(cl_d, "Max", "200.0")

    ge_north = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (brk_loc, "Y"), -2500.0, 1600, 290)
    above_void = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (feet_z, None), -55.0, 1780, 290)
    valid_w_bounds = gb.math_op("KismetMathLibrary.BooleanAND", (ge_north, None), (above_void, None), 1960, 290)
    sub_d = gb.node("KismetMathLibrary.SelectFloat", 2140, 220)
    gb.link(cl_d, None, sub_d, "A")
    gb.set_val(sub_d, "B", "0.0")
    gb.link(valid_w_bounds, None, sub_d, "bPickA")

    in_water = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (sub_d, None), 2.0, 2320, 160)
    div_da = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (sub_d, None), 95.0, 2320, 260)
    depth_a = gb.node("KismetMathLibrary.FClamp", 2500, 260)
    gb.link(div_da, None, depth_a, "Value")
    gb.set_val(depth_a, "Min", "0.0")
    gb.set_val(depth_a, "Max", "1.0")
    drag_a = gb.node("KismetMathLibrary.Sqrt", 2680, 260)
    gb.link(depth_a, None, drag_a, "A")

    spd_div = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (h_spd, None), 320.0, 2320, 410)
    spd_n_raw = gb.node("KismetMathLibrary.FClamp", 2500, 410)
    gb.link(spd_div, None, spd_n_raw, "Value")
    gb.set_val(spd_n_raw, "Min", "0.0")
    gb.set_val(spd_n_raw, "Max", "1.0")
    spd_n = gb.node("KismetMathLibrary.SelectFloat", 2680, 410)
    gb.link(spd_n_raw, None, spd_n, "A")
    gb.set_val(spd_n, "B", "0.0")
    gb.link(in_water, None, spd_n, "bPickA")

    # Smooth WakeAlpha & velocity direction so bow wave / Kelvin wake never pop on short key taps
    g_wake = gb.get_var("WakeAlpha", 2320, 560)
    wake_tgt = gb.node("KismetMathLibrary.SelectFloat", 2500, 560)
    gb.link(spd_n, None, wake_tgt, "A")
    gb.set_val(wake_tgt, "B", "0.0")
    gb.link(not_fall, None, wake_tgt, "bPickA")
    wake_rising = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (wake_tgt, None), (g_wake, "WakeAlpha"), 2500, 660)
    wake_ispd = gb.node("KismetMathLibrary.SelectFloat", 2680, 660)
    gb.set_val(wake_ispd, "A", "2.0")
    gb.set_val(wake_ispd, "B", "1.4")
    gb.link(wake_rising, None, wake_ispd, "bPickA")
    fi_wake = gb.node("KismetMathLibrary.FInterpTo", 2860, 580)
    gb.link(g_wake, "WakeAlpha", fi_wake, "Current")
    gb.link(wake_tgt, None, fi_wake, "Target")
    gb.link(dt[0], dt[1], fi_wake, "DeltaTime")
    gb.link(wake_ispd, None, fi_wake, "InterpSpeed")
    s_wake = gb.set_var("WakeAlpha", 1500, -180)
    gb.link(fi_wake, None, s_wake, "WakeAlpha")

    has_vel = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (h_spd, None), 14.0, 2320, 780)
    safe_spd = gb.math_op("KismetMathLibrary.FMax", (h_spd, None), 1.0, 2320, 880)
    nvx = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (brk_vel, "X"), (safe_spd, None), 2500, 820)
    nvy = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (brk_vel, "Y"), (safe_spd, None), 2500, 920)
    g_svx = gb.get_var("SmoothVelX", 2320, 980)
    g_svy = gb.get_var("SmoothVelY", 2320, 1060)
    svx_tgt = gb.node("KismetMathLibrary.SelectFloat", 2680, 820)
    gb.link(nvx, None, svx_tgt, "A")
    gb.link(g_svx, "SmoothVelX", svx_tgt, "B")
    gb.link(has_vel, None, svx_tgt, "bPickA")
    svy_tgt = gb.node("KismetMathLibrary.SelectFloat", 2680, 940)
    gb.link(nvy, None, svy_tgt, "A")
    gb.link(g_svy, "SmoothVelY", svy_tgt, "B")
    gb.link(has_vel, None, svy_tgt, "bPickA")
    fi_svx = gb.node("KismetMathLibrary.FInterpTo", 2860, 820)
    gb.link(g_svx, "SmoothVelX", fi_svx, "Current")
    gb.link(svx_tgt, None, fi_svx, "Target")
    gb.link(dt[0], dt[1], fi_svx, "DeltaTime")
    gb.set_val(fi_svx, "InterpSpeed", "8.0")
    fi_svy = gb.node("KismetMathLibrary.FInterpTo", 2860, 960)
    gb.link(g_svy, "SmoothVelY", fi_svy, "Current")
    gb.link(svy_tgt, None, fi_svy, "Target")
    gb.link(dt[0], dt[1], fi_svy, "DeltaTime")
    gb.set_val(fi_svy, "InterpSpeed", "8.0")
    wake_was_still = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (g_wake, "WakeAlpha"), 0.08, 2680, 1080)
    is_fresh_dir = gb.math_op("KismetMathLibrary.BooleanAND", (has_vel, None), (wake_was_still, None), 2860, 1080)
    svx_fin = gb.node("KismetMathLibrary.SelectFloat", 3040, 820)
    gb.link(nvx, None, svx_fin, "A")
    gb.link(fi_svx, None, svx_fin, "B")
    gb.link(is_fresh_dir, None, svx_fin, "bPickA")
    svy_fin = gb.node("KismetMathLibrary.SelectFloat", 3040, 960)
    gb.link(nvy, None, svy_fin, "A")
    gb.link(fi_svy, None, svy_fin, "B")
    gb.link(is_fresh_dir, None, svy_fin, "bPickA")
    s_svx = gb.set_var("SmoothVelX", 1740, -180)
    gb.link(svx_fin, None, s_svx, "SmoothVelX")
    s_svy = gb.set_var("SmoothVelY", 1980, -180)
    gb.link(svy_fin, None, s_svy, "SmoothVelY")

    # Push live parameters directly to WaterMID_Main & WaterMID_South!
    wp_t = gb.node("self.SetWaterScalar", 1120, 0)
    gb.set_val(wp_t, "ParamName", "SimTime")
    gb.link(s_st, "Output_Get", wp_t, "Value")

    wp_da = gb.node("self.SetWaterScalar", 1380, 0)
    gb.set_val(wp_da, "ParamName", "SubmersionAlpha")
    gb.link(depth_a, None, wp_da, "Value")

    shader_wz = gb.node("KismetMathLibrary.SelectFloat", 2680, 320)
    gb.set_val(shader_wz, "A", "554.0")
    gb.set_val(shader_wz, "B", "42.0")
    gb.link(is_upper, None, shader_wz, "bPickA")
    mk_ppos = gb.node("make LinearColor", 2860, 340)
    gb.link(brk_loc, "X", mk_ppos, "R")
    gb.link(brk_loc, "Y", mk_ppos, "G")
    gb.link(shader_wz, None, mk_ppos, "B")
    gb.link(s_wake, "Output_Get", mk_ppos, "A")
    wp_pp = gb.node("self.SetWaterVector", 1640, 0)
    gb.set_val(wp_pp, "ParamName", "PlayerPos")
    gb.link(mk_ppos, None, wp_pp, "Value")

    mk_pvel = gb.node("make LinearColor", 2860, 480)
    gb.link(s_svx, "Output_Get", mk_pvel, "R")
    gb.link(s_svy, "Output_Get", mk_pvel, "G")
    wp_pv = gb.node("self.SetWaterVector", 1900, 0)
    gb.set_val(wp_pv, "ParamName", "PlayerVel")
    gb.link(mk_pvel, None, wp_pv, "Value")

    # Crouch (LeftControl) & Slow Walk (LeftShift) gated by NOT bMenuOpen
    g_pctrl = gb.get_var("PlayerCtrl", 1840, -340)
    iv_pctrl = gb.node("KismetSystemLibrary.IsValid", 2000, -340)
    gb.link(g_pctrl, "PlayerCtrl", iv_pctrl, "Object")
    g_mopen = gb.get_var("bMenuOpen", 2000, -400)
    not_mopen = gb.node("KismetMathLibrary.Not_PreBool", 2160, -400)
    gb.link(g_mopen, "bMenuOpen", not_mopen, "A")
    can_mod = gb.math_op("KismetMathLibrary.BooleanAND", (iv_pctrl, None), (not_mopen, None), 2300, -370)
    k_cr = gb.node("PlayerController.IsInputKeyDown", 2120, -280)
    gb.link(g_pctrl, "PlayerCtrl", k_cr, "self")
    gb.set_val(k_cr, "Key", "LeftControl")
    k_sh = gb.node("PlayerController.IsInputKeyDown", 2120, -200)
    gb.link(g_pctrl, "PlayerCtrl", k_sh, "self")
    gb.set_val(k_sh, "Key", "LeftShift")
    is_crouch = gb.math_op("KismetMathLibrary.BooleanAND", (can_mod, None), (k_cr, "ReturnValue"), 2460, -280)
    is_slow = gb.math_op("KismetMathLibrary.BooleanAND", (can_mod, None), (k_sh, "ReturnValue"), 2460, -200)
    sm_sh = gb.node("KismetMathLibrary.SelectFloat", 2620, -240)
    gb.set_val(sm_sh, "A", "0.42")
    gb.set_val(sm_sh, "B", "1.0")
    gb.link(is_slow, None, sm_sh, "bPickA")
    spd_mult = gb.node("KismetMathLibrary.SelectFloat", 2780, -260)
    gb.set_val(spd_mult, "A", "0.55")
    gb.link(sm_sh, None, spd_mult, "B")
    gb.link(is_crouch, None, spd_mult, "bPickA")

    # Stronger, unmistakable hydrodynamic wading physics (+ crouch / slow-walk multiplier)
    def set_cmc_lerp(prop_ref, a_val, b_val, alpha_node, x_exec, y_math, mult_node=None):
        lp = gb.node("KismetMathLibrary.Lerp", x_exec, y_math)
        gb.set_val(lp, "A", str(a_val))
        gb.set_val(lp, "B", str(b_val))
        gb.link(alpha_node, None, lp, "Alpha")
        val_node = lp
        if mult_node is not None:
            val_node = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (lp, None), (mult_node, None), x_exec + 120, y_math - 60)
        st = gb.node(f"set CharacterMovementComponent.{prop_ref}", x_exec, 0)
        gb.link(g_mc, "MoveComp", st, "self")
        gb.link(val_node, None, st, prop_ref)
        return st

    cm_spd = set_cmc_lerp("MaxWalkSpeed", 580.0, 195.0, drag_a, 2220, -180, mult_node=spd_mult)
    cm_fric = set_cmc_lerp("GroundFriction", 8.0, 1.6, drag_a, 2500, -180)
    cm_brk = set_cmc_lerp("BrakingDecelerationWalking", 2048.0, 220.0, drag_a, 2780, -180)
    cm_acc = set_cmc_lerp("MaxAcceleration", 2048.0, 480.0, drag_a, 3060, -180)
    cm_jmp = set_cmc_lerp("JumpZVelocity", 420.0, 205.0, drag_a, 3340, -180)
    cm_grv = set_cmc_lerp("GravityScale", 1.0, 0.52, depth_a, 3620, -180)

    # Track wet-feet duration after leaving water (7.5s decay)
    g_wet = gb.get_var("WetFeetTimer", 3420, -340)
    wet_sub = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_wet, "WetFeetTimer"), dt, 3600, -340)
    wet_dec = gb.math_op("KismetMathLibrary.FMax", (wet_sub, None), 0.0, 3780, -340)
    wet_sel = gb.node("KismetMathLibrary.SelectFloat", 3960, -340)
    gb.set_val(wet_sel, "A", "7.5")
    gb.link(wet_dec, None, wet_sel, "B")
    gb.link(in_water, None, wet_sel, "bPickA")
    s_wet = gb.set_var("WetFeetTimer", 3900, -180)
    gb.link(wet_sel, None, s_wet, "WetFeetTimer")

    gb.flow(s_st, s_upper, wp_t, wp_da, s_wake, s_svx, s_svy, wp_pp, wp_pv, cm_spd, cm_fric, cm_brk, cm_acc, cm_jmp, cm_grv, s_wet)

    surf_pos = gb.node("KismetMathLibrary.MakeVector", 3220, 320)
    gb.link(brk_loc, "X", surf_pos, "X")
    gb.link(brk_loc, "Y", surf_pos, "Y")
    gb.link(wz, None, surf_pos, "Z")

    dry_pos = gb.node("KismetMathLibrary.MakeVector", 3420, 320)
    gb.link(brk_loc, "X", dry_pos, "X")
    gb.link(brk_loc, "Y", dry_pos, "Y")
    gb.link(feet_z, None, dry_pos, "Z")

    seq = gb.node("|ExecutionSequence", 4140, 0)
    bge.add_node_pin(seq)  # then_2
    bge.add_node_pin(seq)  # then_3
    bge.add_node_pin(seq)  # then_4
    bge.add_node_pin(seq)  # then_5
    bge.add_node_pin(seq)  # then_6
    bge.add_node_pin(seq)  # then_7
    gb.flow(s_wet, seq)

    # ---- SEQ 0: Entry / Exit / Landing splashes + plunge camera dip + buoyancy cushion ----
    gt_boot = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (s_st, "Output_Get"), 0.4, 3940, 300)
    br_boot = gb.node("|IfThenElse", 4160, 120)
    gb.link(seq, "then_0", br_boot, None)
    gb.link(gt_boot, None, br_boot, "Condition")

    g_was_w = gb.get_var("bWasInWater", 4160, 360)
    g_was_f = gb.get_var("bWasFalling", 4160, 440)
    g_prev_vz = gb.get_var("PrevVelZ", 4160, 520)

    not_was_w = gb.node("KismetMathLibrary.Not_PreBool", 4360, 360)
    gb.link(g_was_w, "bWasInWater", not_was_w, "A")
    entered = gb.math_op("KismetMathLibrary.BooleanAND", (in_water, None), (not_was_w, None), 4540, 280)

    not_in_w = gb.node("KismetMathLibrary.Not_PreBool", 4360, 260)
    gb.link(in_water, None, not_in_w, "A")
    exited = gb.math_op("KismetMathLibrary.BooleanAND", (not_in_w, None), (g_was_w, "bWasInWater"), 4540, 410)

    plunge_vel = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (g_prev_vz, "PrevVelZ"), -140.0, 4540, 520)
    landed_vel = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (g_prev_vz, "PrevVelZ"), -150.0, 4540, 620)
    land_a = gb.math_op("KismetMathLibrary.BooleanAND", (in_water, None), (g_was_f, "bWasFalling"), 4720, 560)
    land_b = gb.math_op("KismetMathLibrary.BooleanAND", (land_a, None), (not_fall, None), 4900, 560)
    landed_w = gb.math_op("KismetMathLibrary.BooleanAND", (land_b, None), (landed_vel, None), 5080, 560)

    br_ent = gb.node("|IfThenElse", 4420, 120)
    gb.link(br_boot, "then", br_ent, None)
    gb.link(entered, None, br_ent, "Condition")

    br_plunge = gb.node("|IfThenElse", 4700, -140)
    gb.link(br_ent, "then", br_plunge, None)
    gb.link(plunge_vel, None, br_plunge, "Condition")

    # Plunge: Heavy splash + huge ripple + 18 forward droplets + buoyancy cushion + plunge dip
    g_att_foot = gb.get_var("AttenFootstep", 4400, -440)
    g_att_spl = gb.get_var("AttenSplash", 4400, -340)
    g_sheavy = gb.get_var("SoundSplashHeavy", 4700, -340)
    ps_plunge = gb.node("GameplayStatics.PlaySoundAtLocation", 4980, -320)
    gb.link(g_sheavy, "SoundSplashHeavy", ps_plunge, "Sound")
    gb.link(g_att_spl, "AttenSplash", ps_plunge, "AttenuationSettings")
    gb.link(surf_pos, None, ps_plunge, "Location")
    gb.set_val(ps_plunge, "VolumeMultiplier", "1.0")
    pitch_p = gb.node("KismetMathLibrary.RandomFloatInRange", 4700, -440)
    gb.set_val(pitch_p, "Min", "0.92")
    gb.set_val(pitch_p, "Max", "1.06")
    gb.link(pitch_p, None, ps_plunge, "PitchMultiplier")

    rip_p = gb.node("self.EmitRipple", 5300, -320)
    gb.link(brk_loc, "X", rip_p, "X")
    gb.link(brk_loc, "Y", rip_p, "Y")
    gb.set_val(rip_p, "Strength", "2.40")

    sp_p = gb.node("self.SpawnSplashBurst", 5540, -320)
    gb.link(surf_pos, None, sp_p, "Origin")
    gb.set_val(sp_p, "Count", "18")
    gb.set_val(sp_p, "SpeedScale", "1.45")

    dip_p = gb.set_var("PlungeDipZ", 5780, -320)
    gb.set_val(dip_p, "PlungeDipZ", "-13.0")

    neg_pvz = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_prev_vz, "PrevVelZ"), -0.35, 5540, -460)
    cl_imp = gb.node("KismetMathLibrary.FClamp", 5720, -460)
    gb.link(neg_pvz, None, cl_imp, "Value")
    gb.set_val(cl_imp, "Min", "0.0")
    gb.set_val(cl_imp, "Max", "210.0")
    mk_imp = gb.node("KismetMathLibrary.MakeVector", 5900, -460)
    gb.link(cl_imp, None, mk_imp, "Z")
    launch = gb.node("Character.LaunchCharacter", 6020, -320)
    gb.link(g_pc, "PlayerChar", launch, "self")
    gb.link(mk_imp, None, launch, "LaunchVelocity")
    gb.set_val(launch, "bXYOverride", "false")
    gb.set_val(launch, "bZOverride", "false")

    gb.link(br_plunge, "then", ps_plunge, None)
    gb.flow(ps_plunge, rip_p, sp_p, dip_p, launch)

    # Walk-in enter: medium splash + ripple + 10 droplets + light dip
    g_senter = gb.get_var("SoundSplashEnter", 4700, 20)
    ps_ent = gb.node("GameplayStatics.PlaySoundAtLocation", 4980, -40)
    gb.link(g_senter, "SoundSplashEnter", ps_ent, "Sound")
    gb.link(g_att_spl, "AttenSplash", ps_ent, "AttenuationSettings")
    gb.link(surf_pos, None, ps_ent, "Location")
    gb.set_val(ps_ent, "VolumeMultiplier", "0.86")
    pitch_e = gb.node("KismetMathLibrary.RandomFloatInRange", 4700, 100)
    gb.set_val(pitch_e, "Min", "0.94")
    gb.set_val(pitch_e, "Max", "1.06")
    gb.link(pitch_e, None, ps_ent, "PitchMultiplier")

    rip_e = gb.node("self.EmitRipple", 5300, -40)
    gb.link(brk_loc, "X", rip_e, "X")
    gb.link(brk_loc, "Y", rip_e, "Y")
    gb.set_val(rip_e, "Strength", "1.50")

    sp_e = gb.node("self.SpawnSplashBurst", 5540, -40)
    gb.link(surf_pos, None, sp_e, "Origin")
    gb.set_val(sp_e, "Count", "10")
    gb.set_val(sp_e, "SpeedScale", "1.05")

    dip_e = gb.set_var("PlungeDipZ", 5780, -40)
    gb.set_val(dip_e, "PlungeDipZ", "-5.5")

    gb.link(br_plunge, "else", ps_ent, None)
    gb.flow(ps_ent, rip_e, sp_e, dip_e)

    # Exited
    br_exit = gb.node("|IfThenElse", 4700, 220)
    gb.link(br_ent, "else", br_exit, None)
    gb.link(exited, None, br_exit, "Condition")

    g_sexit = gb.get_var("SoundSplashExit", 4700, 340)
    ps_ex = gb.node("GameplayStatics.PlaySoundAtLocation", 4980, 220)
    gb.link(g_sexit, "SoundSplashExit", ps_ex, "Sound")
    gb.link(g_att_spl, "AttenSplash", ps_ex, "AttenuationSettings")
    gb.link(surf_pos, None, ps_ex, "Location")
    gb.set_val(ps_ex, "VolumeMultiplier", "0.68")
    gb.set_val(ps_ex, "PitchMultiplier", "1.0")
    rip_ex = gb.node("self.EmitRipple", 5300, 220)
    gb.link(brk_loc, "X", rip_ex, "X")
    gb.link(brk_loc, "Y", rip_ex, "Y")
    gb.set_val(rip_ex, "Strength", "1.05")
    gb.link(br_exit, "then", ps_ex, None)
    gb.flow(ps_ex, rip_ex)

    # Landed inside water
    br_land = gb.node("|IfThenElse", 4980, 460)
    gb.link(br_exit, "else", br_land, None)
    gb.link(landed_w, None, br_land, "Condition")

    ps_ld = gb.node("GameplayStatics.PlaySoundAtLocation", 5300, 460)
    gb.link(g_sheavy, "SoundSplashHeavy", ps_ld, "Sound")
    gb.link(g_att_spl, "AttenSplash", ps_ld, "AttenuationSettings")
    gb.link(surf_pos, None, ps_ld, "Location")
    gb.set_val(ps_ld, "VolumeMultiplier", "0.95")
    gb.link(pitch_p, None, ps_ld, "PitchMultiplier")
    rip_ld = gb.node("self.EmitRipple", 5600, 460)
    gb.link(brk_loc, "X", rip_ld, "X")
    gb.link(brk_loc, "Y", rip_ld, "Y")
    gb.set_val(rip_ld, "Strength", "2.10")
    sp_ld = gb.node("self.SpawnSplashBurst", 5840, 460)
    gb.link(surf_pos, None, sp_ld, "Origin")
    gb.set_val(sp_ld, "Count", "14")
    gb.set_val(sp_ld, "SpeedScale", "1.30")
    dip_ld = gb.set_var("PlungeDipZ", 6080, 460)
    gb.set_val(dip_ld, "PlungeDipZ", "-10.5")
    gb.link(br_land, "then", ps_ld, None)
    gb.flow(ps_ld, rip_ld, sp_ld, dip_ld)

    # Dry porcelain tile landing (not in water, was falling, now grounded, PrevVelZ < -180)
    ld_dry_vel = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (g_prev_vz, "PrevVelZ"), -180.0, 4980, 660)
    ld_dry_a = gb.math_op("KismetMathLibrary.BooleanAND", (not_in_w, None), (g_was_f, "bWasFalling"), 5160, 660)
    ld_dry_b = gb.math_op("KismetMathLibrary.BooleanAND", (ld_dry_a, None), (not_fall, None), 5340, 660)
    landed_dry = gb.math_op("KismetMathLibrary.BooleanAND", (ld_dry_b, None), (ld_dry_vel, None), 5520, 660)
    br_ld_dry = gb.node("|IfThenElse", 5300, 620)
    gb.link(br_land, "else", br_ld_dry, None)
    gb.link(landed_dry, None, br_ld_dry, "Condition")

    g_sland = gb.get_var("SoundTileLand", 5300, 760)
    ld_neg_v = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_prev_vz, "PrevVelZ"), -1.0, 5500, 760)
    ld_div_v = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (ld_neg_v, None), 450.0, 5680, 760)
    ld_vol = gb.node("KismetMathLibrary.FClamp", 5860, 760)
    gb.link(ld_div_v, None, ld_vol, "Value")
    gb.set_val(ld_vol, "Min", "0.45")
    gb.set_val(ld_vol, "Max", "1.0")
    ps_ld_dry = gb.node("GameplayStatics.PlaySoundAtLocation", 5640, 620)
    gb.link(g_sland, "SoundTileLand", ps_ld_dry, "Sound")
    gb.link(g_att_foot, "AttenFootstep", ps_ld_dry, "AttenuationSettings")
    gb.link(dry_pos, None, ps_ld_dry, "Location")
    gb.link(ld_vol, None, ps_ld_dry, "VolumeMultiplier")
    gb.set_val(ps_ld_dry, "PitchMultiplier", "1.0")
    gb.link(br_ld_dry, "then", ps_ld_dry, None)

    # ---- SEQ 1: Distance-driven Footstep / Wading Cadence (Forward-offset visible ripples!) ----
    gt_mov = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (h_spd, None), 20.0, 3940, 920)
    can_step = gb.math_op("KismetMathLibrary.BooleanAND", (not_fall, None), (gt_mov, None), 4160, 920)
    br_can_st = gb.node("|IfThenElse", 4160, 780)
    gb.link(seq, "then_1", br_can_st, None)
    gb.link(can_step, None, br_can_st, "Condition")

    g_sdist = gb.get_var("StepDistance", 4160, 1040)
    delta_d = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (h_spd, None), dt, 4340, 1040)
    new_sd = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_sdist, "StepDistance"), (delta_d, None), 4520, 1040)
    s_sdist = gb.set_var("StepDistance", 4420, 780)
    gb.link(new_sd, None, s_sdist, "StepDistance")
    gb.link(br_can_st, "then", s_sdist, None)

    stride_w = gb.node("KismetMathLibrary.Lerp", 4520, 1180)
    gb.set_val(stride_w, "A", "172.0")
    gb.set_val(stride_w, "B", "132.0")
    gb.link(depth_a, None, stride_w, "Alpha")
    stride = gb.node("KismetMathLibrary.SelectFloat", 4720, 1180)
    gb.link(stride_w, None, stride, "A")
    gb.set_val(stride, "B", "235.0")
    gb.link(in_water, None, stride, "bPickA")

    ge_step = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (s_sdist, "Output_Get"), (stride, None), 4720, 1020)
    br_fire_st = gb.node("|IfThenElse", 4720, 780)
    gb.link(s_sdist, None, br_fire_st, None)
    gb.link(ge_step, None, br_fire_st, "Condition")

    s_sd_zero = gb.set_var("StepDistance", 4980, 780)
    gb.set_val(s_sd_zero, "StepDistance", "0.0")
    g_side = gb.get_var("StepSide", 4980, 960)
    neg_side = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_side, "StepSide"), -1.0, 5160, 960)
    s_side = gb.set_var("StepSide", 5220, 780)
    gb.link(neg_side, None, s_side, "StepSide")

    # Offset ripple center 34 cm ahead + 18 cm left/right so every ring expands clearly in view
    fwd_off = gb.math_op("KismetMathLibrary.Multiply_VectorFloat", (p_fwd, None), 34.0, 5360, 1120)
    side_lat = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (s_side, "Output_Get"), 18.0, 5360, 1000)
    side_off = gb.math_op("KismetMathLibrary.Multiply_VectorFloat", (p_rgt, None), (side_lat, None), 5540, 1020)
    fs_off = gb.math_op("KismetMathLibrary.Add_VectorVector", (fwd_off, None), (side_off, None), 5720, 1060)
    foot_pos = gb.math_op("KismetMathLibrary.Add_VectorVector", (surf_pos, None), (fs_off, None), 5900, 1060)
    brk_fp = gb.node("KismetMathLibrary.BreakVector", 6080, 1060)
    gb.link(foot_pos, None, brk_fp, "InVec")

    sv_div = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (h_spd, None), 320.0, 5540, 1220)
    spd_vol = gb.node("KismetMathLibrary.FClamp", 5740, 1220)
    gb.link(sv_div, None, spd_vol, "Value")
    gb.set_val(spd_vol, "Min", "0.55")
    gb.set_val(spd_vol, "Max", "1.0")

    br_step_w = gb.node("|IfThenElse", 5500, 780)
    gb.link(br_fire_st, "then", s_sd_zero, None)
    gb.flow(s_sd_zero, s_side, br_step_w)
    gb.link(in_water, None, br_step_w, "Condition")

    is_deep = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (sub_d, None), 50.0, 5740, 920)
    br_deep = gb.node("|IfThenElse", 5780, 720)
    gb.link(br_step_w, "then", br_deep, None)
    gb.link(is_deep, None, br_deep, "Condition")

    # Deep step
    g_sdeep = gb.get_var("SoundDeepStep", 5780, 580)
    vol_deep = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (spd_vol, None), 1.28, 5980, 580)
    ps_dp = gb.node("GameplayStatics.PlaySoundAtLocation", 6100, 620)
    gb.link(g_sdeep, "SoundDeepStep", ps_dp, "Sound")
    gb.link(g_att_foot, "AttenFootstep", ps_dp, "AttenuationSettings")
    gb.link(foot_pos, None, ps_dp, "Location")
    gb.link(vol_deep, None, ps_dp, "VolumeMultiplier")
    rip_dp = gb.node("self.EmitRipple", 6400, 620)
    gb.link(brk_fp, "X", rip_dp, "X")
    gb.link(brk_fp, "Y", rip_dp, "Y")
    gb.set_val(rip_dp, "Strength", "1.75")
    sp_dp = gb.node("self.SpawnSplashBurst", 6640, 620)
    gb.link(foot_pos, None, sp_dp, "Origin")
    gb.set_val(sp_dp, "Count", "9")
    gb.set_val(sp_dp, "SpeedScale", "1.15")
    s_cd_dp = gb.set_var("MoveRippleCooldown", 6880, 620)
    gb.set_val(s_cd_dp, "MoveRippleCooldown", "0.28")
    gb.link(br_deep, "then", ps_dp, None)
    gb.flow(ps_dp, rip_dp, sp_dp, s_cd_dp)

    # Shallow step
    g_sshal = gb.get_var("SoundShallowStep", 5780, 860)
    vol_shal = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (spd_vol, None), 1.18, 5980, 860)
    ps_sh = gb.node("GameplayStatics.PlaySoundAtLocation", 6100, 840)
    gb.link(g_sshal, "SoundShallowStep", ps_sh, "Sound")
    gb.link(g_att_foot, "AttenFootstep", ps_sh, "AttenuationSettings")
    gb.link(foot_pos, None, ps_sh, "Location")
    gb.link(vol_shal, None, ps_sh, "VolumeMultiplier")
    rip_sh = gb.node("self.EmitRipple", 6400, 840)
    gb.link(brk_fp, "X", rip_sh, "X")
    gb.link(brk_fp, "Y", rip_sh, "Y")
    gb.set_val(rip_sh, "Strength", "1.35")
    sp_sh = gb.node("self.SpawnSplashBurst", 6640, 840)
    gb.link(foot_pos, None, sp_sh, "Origin")
    gb.set_val(sp_sh, "Count", "6")
    gb.set_val(sp_sh, "SpeedScale", "0.95")
    s_cd_sh = gb.set_var("MoveRippleCooldown", 6880, 840)
    gb.set_val(s_cd_sh, "MoveRippleCooldown", "0.28")
    gb.link(br_deep, "else", ps_sh, None)
    gb.flow(ps_sh, rip_sh, sp_sh, s_cd_sh)

    # Dry porcelain tile step (wet-feet variant while WetFeetTimer > 0)
    g_stile = gb.get_var("SoundTileStep", 5780, 1080)
    g_stile_wet = gb.get_var("SoundTileStepWet", 5780, 1200)
    vol_tile = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (spd_vol, None), 0.95, 5980, 1080)
    is_wet_feet = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (s_wet, "Output_Get"), 0.0, 5780, 1300)
    br_wet_tl = gb.node("|IfThenElse", 5940, 1080)
    gb.link(br_step_w, "else", br_wet_tl, None)
    gb.link(is_wet_feet, None, br_wet_tl, "Condition")

    ps_tl_wet = gb.node("GameplayStatics.PlaySoundAtLocation", 6220, 1040)
    gb.link(g_stile_wet, "SoundTileStepWet", ps_tl_wet, "Sound")
    gb.link(g_att_foot, "AttenFootstep", ps_tl_wet, "AttenuationSettings")
    gb.link(dry_pos, None, ps_tl_wet, "Location")
    gb.link(vol_tile, None, ps_tl_wet, "VolumeMultiplier")
    gb.link(br_wet_tl, "then", ps_tl_wet, None)

    ps_tl = gb.node("GameplayStatics.PlaySoundAtLocation", 6220, 1220)
    gb.link(g_stile, "SoundTileStep", ps_tl, "Sound")
    gb.link(g_att_foot, "AttenFootstep", ps_tl, "AttenuationSettings")
    gb.link(dry_pos, None, ps_tl, "Location")
    gb.link(vol_tile, None, ps_tl, "VolumeMultiplier")
    gb.link(br_wet_tl, "else", ps_tl, None)

    # ---- SEQ 2: Continuous Wading Audio Loop Modulation ----
    g_wcomp = gb.get_var("WadeAudioComp", 3940, 1520)
    iv_wcomp = gb.node("KismetSystemLibrary.IsValid", 4140, 1520)
    gb.link(g_wcomp, "WadeAudioComp", iv_wcomp, "Object")
    br_wcomp = gb.node("|IfThenElse", 4160, 1380)
    gb.link(seq, "then_2", br_wcomp, None)
    gb.link(iv_wcomp, None, br_wcomp, "Condition")

    w_on_gnd = gb.math_op("KismetMathLibrary.BooleanAND", (in_water, None), (not_fall, None), 4340, 1580)
    w_sm15 = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (h_spd, None), 15.0, 4340, 1680)
    w_sdiv = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (w_sm15, None), 300.0, 4500, 1680)
    w_scl = gb.node("KismetMathLibrary.FClamp", 4660, 1680)
    gb.link(w_sdiv, None, w_scl, "Value")
    gb.set_val(w_scl, "Min", "0.0")
    gb.set_val(w_scl, "Max", "1.0")
    w_dl = gb.node("KismetMathLibrary.Lerp", 4660, 1790)
    gb.set_val(w_dl, "A", "0.16")
    gb.set_val(w_dl, "B", "0.32")
    gb.link(depth_a, None, w_dl, "Alpha")
    w_tgt_on = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (w_scl, None), (w_dl, None), 4840, 1720)
    w_tgt = gb.node("KismetMathLibrary.SelectFloat", 5000, 1660)
    gb.link(w_tgt_on, None, w_tgt, "A")
    gb.set_val(w_tgt, "B", "0.0")
    gb.link(w_on_gnd, None, w_tgt, "bPickA")

    g_cwvol = gb.get_var("CurrentWadeVol", 5000, 1540)
    fi_wvol = gb.node("KismetMathLibrary.FInterpTo", 5180, 1580)
    gb.link(g_cwvol, "CurrentWadeVol", fi_wvol, "Current")
    gb.link(w_tgt, None, fi_wvol, "Target")
    gb.link(dt[0], dt[1], fi_wvol, "DeltaTime")
    gb.set_val(fi_wvol, "InterpSpeed", "5.0")

    s_cwvol = gb.set_var("CurrentWadeVol", 4500, 1380)
    gb.link(fi_wvol, None, s_cwvol, "CurrentWadeVol")

    max_vol = gb.math_op("KismetMathLibrary.FMax", (s_cwvol, "Output_Get"), 0.0001, 5400, 1580)
    set_wvol = gb.node("AudioComponent.SetVolumeMultiplier", 4800, 1380)
    gb.link(g_wcomp, "WadeAudioComp", set_wvol, "self")
    gb.link(max_vol, None, set_wvol, "NewVolumeMultiplier")

    w_pitch_l = gb.node("KismetMathLibrary.Lerp", 5180, 1740)
    gb.set_val(w_pitch_l, "A", "0.95")
    gb.set_val(w_pitch_l, "B", "1.05")
    gb.link(spd_n, None, w_pitch_l, "Alpha")
    set_wpitch = gb.node("AudioComponent.SetPitchMultiplier", 5100, 1380)
    gb.link(g_wcomp, "WadeAudioComp", set_wpitch, "self")
    gb.link(w_pitch_l, None, set_wpitch, "NewPitchMultiplier")

    gb.link(br_wcomp, "then", s_cwvol, None)
    gb.flow(s_cwvol, set_wvol, set_wpitch)

    # ---- SEQ 3: Amplified Wading Camera Bob + Lateral Sway + Plunge Dip ----
    g_cam = gb.get_var("CamComp", 3940, 2060)
    iv_cam = gb.node("KismetSystemLibrary.IsValid", 4140, 2060)
    gb.link(g_cam, "CamComp", iv_cam, "Object")
    br_cam = gb.node("|IfThenElse", 4160, 1940)
    gb.link(seq, "then_3", br_cam, None)
    gb.link(iv_cam, None, br_cam, "Condition")

    gt_18 = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (h_spd, None), 18.0, 4340, 2120)
    bob_act = gb.math_op("KismetMathLibrary.BooleanAND", (not_fall, None), (gt_18, None), 4520, 2120)
    b_rate_d = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (h_spd, None), 68.0, 4340, 2220)
    b_rate = gb.node("KismetMathLibrary.FClamp", 4520, 2220)
    gb.link(b_rate_d, None, b_rate, "Value")
    gb.set_val(b_rate, "Min", "0.0")
    gb.set_val(b_rate, "Max", "7.0")
    b_inc_raw = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", dt, (b_rate, None), 4700, 2220)
    b_inc = gb.node("KismetMathLibrary.SelectFloat", 4860, 2180)
    gb.link(b_inc_raw, None, b_inc, "A")
    gb.set_val(b_inc, "B", "0.0")
    gb.link(bob_act, None, b_inc, "bPickA")

    g_bphase = gb.get_var("BobPhase", 4860, 2060)
    new_bp = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_bphase, "BobPhase"), (b_inc, None), 5040, 2100)
    s_bphase = gb.set_var("BobPhase", 4500, 1940)
    gb.link(new_bp, None, s_bphase, "BobPhase")

    bp2 = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (s_bphase, "Output_Get"), 2.0, 5220, 2100)
    sin_bp = gb.node("KismetMathLibrary.Sin", 5380, 2100)
    gb.link(bp2, None, sin_bp, "A")
    cos_bp = gb.node("KismetMathLibrary.Cos", 5380, 2440)
    gb.link(s_bphase, "Output_Get", cos_bp, "A")

    amp_d = gb.node("KismetMathLibrary.Lerp", 5220, 2220)
    gb.set_val(amp_d, "A", "1.8")
    gb.set_val(amp_d, "B", "4.8")
    gb.link(depth_a, None, amp_d, "Alpha")
    mv_bob_a = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sin_bp, None), (spd_n, None), 5540, 2100)
    mv_bob_b = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (mv_bob_a, None), (amp_d, None), 5700, 2120)
    mv_bob = gb.node("KismetMathLibrary.SelectFloat", 5860, 2120)
    gb.link(mv_bob_b, None, mv_bob, "A")
    gb.set_val(mv_bob, "B", "0.0")
    gb.link(not_fall, None, mv_bob, "bPickA")

    sway_amp = gb.node("KismetMathLibrary.Lerp", 5220, 2520)
    gb.set_val(sway_amp, "A", "0.6")
    gb.set_val(sway_amp, "B", "2.4")
    gb.link(depth_a, None, sway_amp, "Alpha")
    sway_a = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (cos_bp, None), (spd_n, None), 5540, 2460)
    sway_b = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sway_a, None), (sway_amp, None), 5700, 2460)
    sway_tgt = gb.node("KismetMathLibrary.SelectFloat", 5860, 2460)
    gb.link(sway_b, None, sway_tgt, "A")
    gb.set_val(sway_tgt, "B", "0.0")
    gb.link(not_fall, None, sway_tgt, "bPickA")

    st_buoy = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (s_st, "Output_Get"), 2.0, 5380, 2320)
    sin_buoy = gb.node("KismetMathLibrary.Sin", 5540, 2320)
    gb.link(st_buoy, None, sin_buoy, "A")
    buoy_1 = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sin_buoy, None), 0.0, 5700, 2320)
    buoy_2 = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (buoy_1, None), (depth_a, None), 5860, 2320)
    idle_buoy = gb.node("KismetMathLibrary.SelectFloat", 6020, 2320)
    gb.link(buoy_2, None, idle_buoy, "A")
    gb.set_val(idle_buoy, "B", "0.0")
    gb.link(w_on_gnd, None, idle_buoy, "bPickA")

    g_bob_en = gb.get_var("bCameraBobEnabled", 6020, 2000)
    bob_en_m = gb.node("KismetMathLibrary.SelectFloat", 6180, 2000)
    gb.set_val(bob_en_m, "A", "1.0")
    gb.set_val(bob_en_m, "B", "0.0")
    gb.link(g_bob_en, "bCameraBobEnabled", bob_en_m, "bPickA")
    bob_raw = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (mv_bob, None), (idle_buoy, None), 6180, 2200)
    bob_tgt = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (bob_raw, None), (bob_en_m, None), 6340, 2060)
    g_cbob = gb.get_var("CurrentBobZ", 6180, 2080)
    fi_bob = gb.node("KismetMathLibrary.FInterpTo", 6360, 2140)
    gb.link(g_cbob, "CurrentBobZ", fi_bob, "Current")
    gb.link(bob_tgt, None, fi_bob, "Target")
    gb.link(dt[0], dt[1], fi_bob, "DeltaTime")
    gb.set_val(fi_bob, "InterpSpeed", "8.0")
    s_cbob = gb.set_var("CurrentBobZ", 4800, 1940)
    gb.link(fi_bob, None, s_cbob, "CurrentBobZ")

    sway_en = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sway_tgt, None), (bob_en_m, None), 6020, 2460)
    g_csway = gb.get_var("CurrentSwayY", 6180, 2460)
    fi_sway = gb.node("KismetMathLibrary.FInterpTo", 6360, 2460)
    gb.link(g_csway, "CurrentSwayY", fi_sway, "Current")
    gb.link(sway_en, None, fi_sway, "Target")
    gb.link(dt[0], dt[1], fi_sway, "DeltaTime")
    gb.set_val(fi_sway, "InterpSpeed", "7.0")
    s_csway = gb.set_var("CurrentSwayY", 5080, 1940)
    gb.link(fi_sway, None, s_csway, "CurrentSwayY")

    g_dip = gb.get_var("PlungeDipZ", 6180, 2600)
    fi_dip = gb.node("KismetMathLibrary.FInterpTo", 6360, 2600)
    gb.link(g_dip, "PlungeDipZ", fi_dip, "Current")
    gb.set_val(fi_dip, "Target", "0.0")
    gb.link(dt[0], dt[1], fi_dip, "DeltaTime")
    gb.set_val(fi_dip, "InterpSpeed", "5.5")
    s_dip = gb.set_var("PlungeDipZ", 5360, 1940)
    gb.link(fi_dip, None, s_dip, "PlungeDipZ")

    crouch_tgt = gb.node("KismetMathLibrary.SelectFloat", 6020, 2680)
    gb.set_val(crouch_tgt, "A", "-46.0")
    gb.set_val(crouch_tgt, "B", "0.0")
    gb.link(is_crouch, None, crouch_tgt, "bPickA")
    g_crz = gb.get_var("CurrentCrouchZ", 6180, 2720)
    fi_crz = gb.node("KismetMathLibrary.FInterpTo", 6360, 2720)
    gb.link(g_crz, "CurrentCrouchZ", fi_crz, "Current")
    gb.link(crouch_tgt, None, fi_crz, "Target")
    gb.link(dt[0], dt[1], fi_crz, "DeltaTime")
    gb.set_val(fi_crz, "InterpSpeed", "9.0")
    s_crz = gb.set_var("CurrentCrouchZ", 5540, 1940)
    gb.link(fi_crz, None, s_crz, "CurrentCrouchZ")

    g_bcamy = gb.get_var("BaseCamY", 6560, 2460)
    g_bcamz = gb.get_var("BaseCamZ", 6560, 2300)
    new_cy = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_bcamy, "BaseCamY"), (s_csway, "Output_Get"), 6740, 2460)
    bob_plus_dip = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (s_cbob, "Output_Get"), (s_dip, "Output_Get"), 6560, 2220)
    bob_dip_cr = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (bob_plus_dip, None), (s_crz, "Output_Get"), 6660, 2280)
    new_cz = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_bcamz, "BaseCamZ"), (bob_dip_cr, None), 6780, 2220)
    cam_rel = gb.node("SceneComponent.RelativeLocation", 6560, 2600)
    gb.link(g_cam, "CamComp", cam_rel, "self")
    brk_cr = gb.node("KismetMathLibrary.BreakVector", 6740, 2600)
    gb.link(cam_rel, "RelativeLocation", brk_cr, "InVec")
    mk_cr = gb.node("KismetMathLibrary.MakeVector", 6920, 2360)
    gb.link(brk_cr, "X", mk_cr, "X")
    gb.link(new_cy, None, mk_cr, "Y")
    gb.link(new_cz, None, mk_cr, "Z")

    set_cam_loc = gb.node("SceneComponent.K2_SetRelativeLocation", 5820, 1940)
    gb.link(g_cam, "CamComp", set_cam_loc, "self")
    gb.link(mk_cr, None, set_cam_loc, "NewLocation")
    gb.set_val(set_cam_loc, "bSweep", "false")
    gb.set_val(set_cam_loc, "bTeleport", "true")

    gb.link(br_cam, "then", s_bphase, None)
    gb.flow(s_bphase, s_cbob, s_csway, s_dip, s_crz, set_cam_loc)

    # ---- SEQ 4: Indoor/Sky Ambience Crossfade & Per-Room Live Reverb Zone Switching ----
    sky_zm = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (brk_loc, "Z"), 360.0, 3940, 2940)
    sky_zd = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (sky_zm, None), 200.0, 4120, 2940)
    sky_a = gb.node("KismetMathLibrary.FClamp", 4300, 2940)
    gb.link(sky_zd, None, sky_a, "Value")
    gb.set_val(sky_a, "Min", "0.0")
    gb.set_val(sky_a, "Max", "1.0")

    g_icomp = gb.get_var("IndoorAmbComp", 4160, 2820)
    iv_icomp = gb.node("KismetSystemLibrary.IsValid", 4340, 2820)
    gb.link(g_icomp, "IndoorAmbComp", iv_icomp, "Object")
    br_icomp = gb.node("|IfThenElse", 4340, 2700)
    gb.link(seq, "then_4", br_icomp, None)
    gb.link(iv_icomp, None, br_icomp, "Condition")

    in_vol_l = gb.node("KismetMathLibrary.Lerp", 4480, 2940)
    gb.set_val(in_vol_l, "A", "0.24")
    gb.set_val(in_vol_l, "B", "0.03")
    gb.link(sky_a, None, in_vol_l, "Alpha")
    set_ivol = gb.node("AudioComponent.SetVolumeMultiplier", 4600, 2700)
    gb.link(g_icomp, "IndoorAmbComp", set_ivol, "self")
    gb.link(in_vol_l, None, set_ivol, "NewVolumeMultiplier")
    gb.link(br_icomp, "then", set_ivol, None)

    g_skcomp = gb.get_var("SkyAmbComp", 4640, 2820)
    iv_skcomp = gb.node("KismetSystemLibrary.IsValid", 4820, 2820)
    gb.link(g_skcomp, "SkyAmbComp", iv_skcomp, "Object")
    br_skcomp = gb.node("|IfThenElse", 4860, 2700)
    gb.link(set_ivol, None, br_skcomp, None)
    gb.link(br_icomp, "else", br_skcomp, None)
    gb.link(iv_skcomp, None, br_skcomp, "Condition")

    sk_vol_l = gb.node("KismetMathLibrary.Lerp", 4940, 2940)
    gb.set_val(sk_vol_l, "A", "0.0001")
    gb.set_val(sk_vol_l, "B", "0.30")
    gb.link(sky_a, None, sk_vol_l, "Alpha")
    set_svol = gb.node("AudioComponent.SetVolumeMultiplier", 5140, 2700)
    gb.link(g_skcomp, "SkyAmbComp", set_svol, "self")
    gb.link(sk_vol_l, None, set_svol, "NewVolumeMultiplier")
    gb.link(br_skcomp, "then", set_svol, None)

    # Room acoustic zone detection (explicitly avoids Room 3 vs Room 4 coordinate overlap!)
    z_is_sky = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (brk_loc, "Z"), 480.0, 4340, 3140)
    z_not_sky = gb.node("KismetMathLibrary.Not_PreBool", 4520, 3140)
    gb.link(z_is_sky, None, z_not_sky, "A")

    z_tx1 = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (brk_loc, "X"), 740.0, 4340, 3260)
    z_ty1 = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (brk_loc, "Y"), 520.0, 4340, 3340)
    z_t_main = gb.math_op("KismetMathLibrary.BooleanAND", (z_tx1, None), (z_ty1, None), 4520, 3280)
    z_tx2 = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (brk_loc, "X"), 2110.0, 4340, 3420)
    z_t_or = gb.math_op("KismetMathLibrary.BooleanOR", (z_t_main, None), (z_tx2, None), 4700, 3340)
    z_is_tunnel = gb.math_op("KismetMathLibrary.BooleanAND", (z_not_sky, None), (z_t_or, None), 4880, 3260)

    z_px = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (brk_loc, "X"), -830.0, 4340, 3520)
    z_is_plaster = gb.math_op("KismetMathLibrary.BooleanAND", (z_not_sky, None), (z_px, None), 4880, 3480)

    z_dx = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (brk_loc, "X"), -880.0, 4340, 3620)
    z_dy = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (brk_loc, "Y"), 760.0, 4340, 3700)
    z_d_xy = gb.math_op("KismetMathLibrary.BooleanAND", (z_dx, None), (z_dy, None), 4520, 3660)
    z_is_dome = gb.math_op("KismetMathLibrary.BooleanAND", (z_not_sky, None), (z_d_xy, None), 4880, 3660)

    g_crz = gb.get_var("CurrentReverbZone", 5140, 3140)

    # Branch chain -> explicitly typed ActivateReverbEffect call per zone (zero wildcard Select pins!)
    br_z_sky = gb.node("|IfThenElse", 5420, 2700)
    gb.link(set_svol, None, br_z_sky, None)
    gb.link(br_skcomp, "else", br_z_sky, None)
    gb.link(z_is_sky, None, br_z_sky, "Condition")

    # Zone 3: Sky Pool Open Air (vol 0.30)
    neq_3 = gb.math_op("KismetMathLibrary.NotEqual_IntInt", (g_crz, "CurrentReverbZone"), 3, 5660, 2600)
    br_c3 = gb.node("|IfThenElse", 5700, 2700)
    gb.link(br_z_sky, "then", br_c3, None)
    gb.link(neq_3, None, br_c3, "Condition")
    s_rz3 = gb.set_var("CurrentReverbZone", 5960, 2700)
    gb.set_val(s_rz3, "CurrentReverbZone", "3")
    g_rv3 = gb.get_var("ReverbSky", 5960, 2820)
    act_3 = gb.node("GameplayStatics.ActivateReverbEffect", 6220, 2700)
    gb.link(g_rv3, "ReverbSky", act_3, "ReverbEffect")
    gb.set_val(act_3, "TagName", "PoolCoreRoomAcoustic")
    gb.set_val(act_3, "Priority", "10.0")
    gb.set_val(act_3, "Volume", "0.30")
    gb.set_val(act_3, "FadeTime", "1.2")
    gb.link(br_c3, "then", s_rz3, None)
    gb.flow(s_rz3, act_3)

    # Zone 4: Room 7 Cathedral Echo Dome (vol 0.95)
    br_z_dome = gb.node("|IfThenElse", 5420, 2860)
    gb.link(br_z_sky, "else", br_z_dome, None)
    gb.link(z_is_dome, None, br_z_dome, "Condition")
    neq_4 = gb.math_op("KismetMathLibrary.NotEqual_IntInt", (g_crz, "CurrentReverbZone"), 4, 5660, 2900)
    br_c4 = gb.node("|IfThenElse", 5700, 2860)
    gb.link(br_z_dome, "then", br_c4, None)
    gb.link(neq_4, None, br_c4, "Condition")
    s_rz4 = gb.set_var("CurrentReverbZone", 5960, 2860)
    gb.set_val(s_rz4, "CurrentReverbZone", "4")
    g_rv4 = gb.get_var("ReverbDome", 5960, 2980)
    act_4 = gb.node("GameplayStatics.ActivateReverbEffect", 6220, 2860)
    gb.link(g_rv4, "ReverbDome", act_4, "ReverbEffect")
    gb.set_val(act_4, "TagName", "PoolCoreRoomAcoustic")
    gb.set_val(act_4, "Priority", "10.0")
    gb.set_val(act_4, "Volume", "0.95")
    gb.set_val(act_4, "FadeTime", "1.2")
    gb.link(br_c4, "then", s_rz4, None)
    gb.flow(s_rz4, act_4)

    # Zone 2: Barrel Tunnel (vol 0.98)
    br_z_tun = gb.node("|IfThenElse", 5420, 3000)
    gb.link(br_z_dome, "else", br_z_tun, None)
    gb.link(z_is_tunnel, None, br_z_tun, "Condition")
    neq_2 = gb.math_op("KismetMathLibrary.NotEqual_IntInt", (g_crz, "CurrentReverbZone"), 2, 5660, 3120)
    br_c2 = gb.node("|IfThenElse", 5700, 3000)
    gb.link(br_z_tun, "then", br_c2, None)
    gb.link(neq_2, None, br_c2, "Condition")
    s_rz2 = gb.set_var("CurrentReverbZone", 5960, 3000)
    gb.set_val(s_rz2, "CurrentReverbZone", "2")
    g_rv2 = gb.get_var("ReverbTunnel", 5960, 3120)
    act_2 = gb.node("GameplayStatics.ActivateReverbEffect", 6220, 3000)
    gb.link(g_rv2, "ReverbTunnel", act_2, "ReverbEffect")
    gb.set_val(act_2, "TagName", "PoolCoreRoomAcoustic")
    gb.set_val(act_2, "Priority", "10.0")
    gb.set_val(act_2, "Volume", "0.98")
    gb.set_val(act_2, "FadeTime", "1.2")
    gb.link(br_c2, "then", s_rz2, None)
    gb.flow(s_rz2, act_2)

    # Zone 1: Plaster Hall (vol 0.72)
    br_z_pla = gb.node("|IfThenElse", 5420, 3300)
    gb.link(br_z_tun, "else", br_z_pla, None)
    gb.link(z_is_plaster, None, br_z_pla, "Condition")
    neq_1 = gb.math_op("KismetMathLibrary.NotEqual_IntInt", (g_crz, "CurrentReverbZone"), 1, 5660, 3420)
    br_c1 = gb.node("|IfThenElse", 5700, 3300)
    gb.link(br_z_pla, "then", br_c1, None)
    gb.link(neq_1, None, br_c1, "Condition")
    s_rz1 = gb.set_var("CurrentReverbZone", 5960, 3300)
    gb.set_val(s_rz1, "CurrentReverbZone", "1")
    g_rv1 = gb.get_var("ReverbPlaster", 5960, 3420)
    act_1 = gb.node("GameplayStatics.ActivateReverbEffect", 6220, 3300)
    gb.link(g_rv1, "ReverbPlaster", act_1, "ReverbEffect")
    gb.set_val(act_1, "TagName", "PoolCoreRoomAcoustic")
    gb.set_val(act_1, "Priority", "10.0")
    gb.set_val(act_1, "Volume", "0.72")
    gb.set_val(act_1, "FadeTime", "1.2")
    gb.link(br_c1, "then", s_rz1, None)
    gb.flow(s_rz1, act_1)

    # Zone 0: Main Pool Hall (vol 0.90)
    neq_0 = gb.math_op("KismetMathLibrary.NotEqual_IntInt", (g_crz, "CurrentReverbZone"), 0, 5660, 3720)
    br_c0 = gb.node("|IfThenElse", 5700, 3600)
    gb.link(br_z_pla, "else", br_c0, None)
    gb.link(neq_0, None, br_c0, "Condition")
    s_rz0 = gb.set_var("CurrentReverbZone", 5960, 3600)
    gb.set_val(s_rz0, "CurrentReverbZone", "0")
    g_rv0 = gb.get_var("ReverbMain", 5960, 3720)
    act_0 = gb.node("GameplayStatics.ActivateReverbEffect", 6220, 3600)
    gb.link(g_rv0, "ReverbMain", act_0, "ReverbEffect")
    gb.set_val(act_0, "TagName", "PoolCoreRoomAcoustic")
    gb.set_val(act_0, "Priority", "10.0")
    gb.set_val(act_0, "Volume", "0.90")
    gb.set_val(act_0, "FadeTime", "1.2")
    gb.link(br_c0, "then", s_rz0, None)
    gb.flow(s_rz0, act_0)

    # ---- SEQ 5: Tap / Movement-Onset & Short-Stop Expanding Ripples ----
    g_mrcd = gb.get_var("MoveRippleCooldown", 3940, 3960)
    cd_sub = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_mrcd, "MoveRippleCooldown"), dt, 4120, 3960)
    cd_cl = gb.math_op("KismetMathLibrary.FMax", (cd_sub, None), 0.0, 4300, 3960)
    s_mrcd = gb.set_var("MoveRippleCooldown", 4160, 3820)
    gb.link(cd_cl, None, s_mrcd, "MoveRippleCooldown")
    gb.link(seq, "then_5", s_mrcd, None)

    in_w_gnd = gb.math_op("KismetMathLibrary.BooleanAND", (in_water, None), (not_fall, None), 4120, 4080)
    is_mov_w = gb.math_op("KismetMathLibrary.BooleanAND", (in_w_gnd, None), (has_vel, None), 4300, 4080)
    cd_ready = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (s_mrcd, "Output_Get"), 0.001, 4480, 3960)
    g_wmov = gb.get_var("bWasMovingInWater", 4300, 4180)
    not_wmov = gb.node("KismetMathLibrary.Not_PreBool", 4480, 4180)
    gb.link(g_wmov, "bWasMovingInWater", not_wmov, "A")
    not_imov = gb.node("KismetMathLibrary.Not_PreBool", 4480, 4280)
    gb.link(is_mov_w, None, not_imov, "A")

    # Branch A: Movement onset / tap push-off ripple
    st_a = gb.math_op("KismetMathLibrary.BooleanAND", (gt_boot, None), (is_mov_w, None), 4660, 3980)
    st_b = gb.math_op("KismetMathLibrary.BooleanAND", (not_wmov, None), (cd_ready, None), 4660, 4080)
    started_mov = gb.math_op("KismetMathLibrary.BooleanAND", (st_a, None), (st_b, None), 4840, 4020)
    br_tap_start = gb.node("|IfThenElse", 4840, 3820)
    gb.link(s_mrcd, None, br_tap_start, None)
    gb.link(started_mov, None, br_tap_start, "Condition")

    tap_dx = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (nvx, None), 26.0, 5040, 3960)
    tap_dy = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (nvy, None), 26.0, 5040, 4040)
    tap_x = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (brk_loc, "X"), (tap_dx, None), 5220, 3960)
    tap_y = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (brk_loc, "Y"), (tap_dy, None), 5220, 4040)
    tap_str = gb.node("KismetMathLibrary.Lerp", 5220, 4120)
    gb.set_val(tap_str, "A", "0.95")
    gb.set_val(tap_str, "B", "1.35")
    gb.link(depth_a, None, tap_str, "Alpha")
    rip_tap = gb.node("self.EmitRipple", 5420, 3800)
    gb.link(tap_x, None, rip_tap, "X")
    gb.link(tap_y, None, rip_tap, "Y")
    gb.link(tap_str, None, rip_tap, "Strength")
    s_cd_tap = gb.set_var("MoveRippleCooldown", 5680, 3800)
    gb.set_val(s_cd_tap, "MoveRippleCooldown", "0.32")
    gb.link(br_tap_start, "then", rip_tap, None)
    gb.flow(rip_tap, s_cd_tap)

    # Branch B: Short-move stop / braking settle ripple
    sp_a = gb.math_op("KismetMathLibrary.BooleanAND", (gt_boot, None), (in_w_gnd, None), 4660, 4220)
    sp_b1 = gb.math_op("KismetMathLibrary.BooleanAND", (not_imov, None), (g_wmov, "bWasMovingInWater"), 4660, 4320)
    sp_b = gb.math_op("KismetMathLibrary.BooleanAND", (sp_b1, None), (cd_ready, None), 4840, 4300)
    stopped_mov = gb.math_op("KismetMathLibrary.BooleanAND", (sp_a, None), (sp_b, None), 5020, 4260)
    br_tap_stop = gb.node("|IfThenElse", 5140, 3960)
    gb.link(br_tap_start, "else", br_tap_stop, None)
    gb.link(stopped_mov, None, br_tap_stop, "Condition")

    stp_dx = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (s_svx, "Output_Get"), 20.0, 5400, 4180)
    stp_dy = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (s_svy, "Output_Get"), 20.0, 5400, 4260)
    stp_x = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (brk_loc, "X"), (stp_dx, None), 5580, 4180)
    stp_y = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (brk_loc, "Y"), (stp_dy, None), 5580, 4260)
    stp_str = gb.node("KismetMathLibrary.Lerp", 5580, 4340)
    gb.set_val(stp_str, "A", "0.68")
    gb.set_val(stp_str, "B", "0.98")
    gb.link(depth_a, None, stp_str, "Alpha")
    rip_stp = gb.node("self.EmitRipple", 5800, 3960)
    gb.link(stp_x, None, rip_stp, "X")
    gb.link(stp_y, None, rip_stp, "Y")
    gb.link(stp_str, None, rip_stp, "Strength")
    s_cd_stp = gb.set_var("MoveRippleCooldown", 6060, 3960)
    gb.set_val(s_cd_stp, "MoveRippleCooldown", "0.32")
    gb.link(br_tap_stop, "then", rip_stp, None)
    gb.flow(rip_stp, s_cd_stp)

    # ---- SEQ 6: Save Frame State ----
    s_ww = gb.set_var("bWasInWater", 4160, 4520)
    gb.link(in_water, None, s_ww, "bWasInWater")
    s_wf = gb.set_var("bWasFalling", 4420, 4520)
    gb.link(is_fall, None, s_wf, "bWasFalling")
    s_pvz = gb.set_var("PrevVelZ", 4680, 4520)
    gb.link(brk_vel, "Z", s_pvz, "PrevVelZ")
    s_wmov = gb.set_var("bWasMovingInWater", 4940, 4520)
    gb.link(is_mov_w, None, s_wmov, "bWasMovingInWater")
    gb.link(seq, "then_6", s_ww, None)
    gb.flow(s_ww, s_wf, s_pvz, s_wmov)

    # ---- SEQ 7: Fall-Out-Of-Bounds Respawn to PlayerStart_PoolCore ----
    g_rfz = gb.get_var("FallRespawnZ", 3940, 4760)
    fell_out = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (brk_loc, "Z"), (g_rfz, "FallRespawnZ"), 4160, 4760)
    br_respawn = gb.node("|IfThenElse", 4340, 4700)
    gb.link(seq, "then_7", br_respawn, None)
    gb.link(fell_out, None, br_respawn, "Condition")

    stop_vel = gb.node("Character.LaunchCharacter", 4600, 4700)
    gb.link(g_pc, "PlayerChar", stop_vel, "self")
    gb.set_val(stop_vel, "LaunchVelocity", "(X=0.0,Y=0.0,Z=0.0)")
    gb.set_val(stop_vel, "bXYOverride", "true")
    gb.set_val(stop_vel, "bZOverride", "true")

    g_sloc = gb.get_var("SpawnLocation", 4680, 4860)
    tp_loc = gb.node("Actor.K2_SetActorLocation", 4880, 4700)
    gb.link(g_pc, "PlayerChar", tp_loc, "self")
    gb.link(g_sloc, "SpawnLocation", tp_loc, "NewLocation")
    gb.set_val(tp_loc, "bSweep", "false")
    gb.set_val(tp_loc, "bTeleport", "true")

    s_r_ww = gb.set_var("bWasInWater", 5160, 4700)
    gb.set_val(s_r_ww, "bWasInWater", "true")
    s_r_wf = gb.set_var("bWasFalling", 5380, 4700)
    gb.set_val(s_r_wf, "bWasFalling", "false")
    s_r_pvz = gb.set_var("PrevVelZ", 5600, 4700)
    gb.set_val(s_r_pvz, "PrevVelZ", "0.0")
    s_r_dip = gb.set_var("PlungeDipZ", 5820, 4700)
    gb.set_val(s_r_dip, "PlungeDipZ", "0.0")
    s_r_wk = gb.set_var("WakeAlpha", 6040, 4700)
    gb.set_val(s_r_wk, "WakeAlpha", "0.0")
    s_r_wm = gb.set_var("bWasMovingInWater", 6260, 4700)
    gb.set_val(s_r_wm, "bWasMovingInWater", "false")

    get_pc0 = gb.node("GameplayStatics.GetPlayerController", 6280, 4860)
    gb.set_val(get_pc0, "PlayerIndex", "0")
    iv_pc0 = gb.node("KismetSystemLibrary.IsValid", 6480, 4860)
    gb.link(get_pc0, "ReturnValue", iv_pc0, "Object")
    br_pc0 = gb.node("|IfThenElse", 6520, 4700)
    gb.link(iv_pc0, None, br_pc0, "Condition")
    g_srot = gb.get_var("SpawnRotation", 6560, 4860)
    set_rot = gb.node("Controller.SetControlRotation", 6760, 4660)
    gb.link(get_pc0, "ReturnValue", set_rot, "self")
    gb.link(g_srot, "SpawnRotation", set_rot, "NewRotation")

    get_pcm = gb.node("GameplayStatics.GetPlayerCameraManager", 6820, 4860)
    gb.set_val(get_pcm, "PlayerIndex", "0")
    iv_pcm = gb.node("KismetSystemLibrary.IsValid", 7040, 4860)
    gb.link(get_pcm, "ReturnValue", iv_pcm, "Object")
    br_pcm = gb.node("|IfThenElse", 7060, 4700)
    gb.link(iv_pcm, None, br_pcm, "Condition")
    fade_in = gb.node("PlayerCameraManager.StartCameraFade", 7320, 4660)
    gb.link(get_pcm, "ReturnValue", fade_in, "self")
    gb.set_val(fade_in, "FromAlpha", "1.0")
    gb.set_val(fade_in, "ToAlpha", "0.0")
    gb.set_val(fade_in, "Duration", "0.65")
    gb.set_val(fade_in, "Color", "(R=0.04,G=0.07,B=0.10,A=1.0)")
    gb.set_val(fade_in, "bShouldFadeAudio", "false")
    gb.set_val(fade_in, "bHoldWhenFinished", "false")

    gb.link(br_respawn, "then", stop_vel, None)
    gb.flow(stop_vel, tp_loc, s_r_ww, s_r_wf, s_r_pvz, s_r_dip, s_r_wk, s_r_wm, br_pc0)
    gb.link(br_pc0, "then", set_rot, None)
    gb.link(set_rot, None, br_pcm, None)
    gb.link(br_pc0, "else", br_pcm, None)
    gb.link(br_pcm, "then", fade_in, None)

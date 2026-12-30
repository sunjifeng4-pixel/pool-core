import unreal
import build_water_system as ws
import build_env_system as env

BP_PATH = ws.BP_PATH
AUDIO_PATH = ws.AUDIO_PATH
bpt = unreal.BlueprintToolset
bel = unreal.BlueprintEditorLibrary
pin_lib = unreal.BlueprintGraphPinLibrary
editor_lib = unreal.EditorAssetLibrary
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()

GraphBuilder = ws.GraphBuilder
add_var = ws.add_var
compile_and_save_bp = ws.compile_and_save_bp
ensure_dir = ws.ensure_dir
delete_if_exists = ws.delete_if_exists


def log(msg):
    unreal.log(f"[PoolCore:Feat] {msg}")


def create_master_sound_mix():
    ensure_dir(AUDIO_PATH)
    full_path = f"{AUDIO_PATH}/SMX_PoolCoreMaster"
    if editor_lib.does_asset_exist(full_path):
        smx = editor_lib.load_asset(full_path)
    else:
        factory = unreal.SoundMixFactory()
        smx = asset_tools.create_asset("SMX_PoolCoreMaster", AUDIO_PATH, unreal.SoundMix, factory)
    if smx is None:
        raise RuntimeError(f"Failed to create SoundMix: {full_path}")
    editor_lib.save_loaded_asset(smx)
    log(f"SoundMix ready: {full_path}")
    return smx


def _sel7_vec(gb, idx_src, vecs, x, y):
    cur = None
    for i, (vx, vy, vz) in enumerate(vecs):
        mv = gb.node("KismetMathLibrary.MakeVector", x, y + i * 70)
        gb.set_val(mv, "X", str(vx))
        gb.set_val(mv, "Y", str(vy))
        gb.set_val(mv, "Z", str(vz))
        if cur is None:
            cur = mv
        else:
            eq = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, i, x + 160, y + i * 70)
            sv = gb.node("KismetMathLibrary.SelectVector", x + 320, y + i * 70)
            gb.link(mv, None, sv, "A")
            gb.link(cur, None, sv, "B")
            gb.link(eq, None, sv, "bPickA")
            cur = sv
    return cur


def _sel7_yaw(gb, idx_src, yaws, x, y):
    cur = None
    for i, yv in enumerate(yaws):
        if cur is None:
            cur = yv
        else:
            eq = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, i, x, y + i * 60)
            sf = gb.node("KismetMathLibrary.SelectFloat", x + 160, y + i * 60)
            gb.set_val(sf, "A", str(yv))
            if isinstance(cur, (int, float)):
                gb.set_val(sf, "B", str(cur))
            else:
                gb.link(cur, None, sf, "B")
            gb.link(eq, None, sf, "bPickA")
            cur = sf
    return cur


def create_bp_player_features(bp_env, bp_water, audio_map, master_mix):
    ensure_dir(BP_PATH)
    full_path = f"{BP_PATH}/BP_PoolCoreFeatures"
    delete_if_exists(full_path)

    bp = bpt.create(BP_PATH, "BP_PoolCoreFeatures", unreal.Actor)
    if bp is None:
        raise RuntimeError("Failed to create BP_PoolCoreFeatures")

    # Public HUD-readable state
    add_var(bp, "bFlashlightOn", "Boolean", "false", "Features")
    add_var(bp, "bPhotoMode", "Boolean", "false", "Features")
    add_var(bp, "bPhotoDoF", "Boolean", "true", "Features")
    add_var(bp, "PhotoFOV", "Float", "65.0", "Features")
    add_var(bp, "bShowPhotoHint", "Boolean", "true", "Features")

    add_var(bp, "bMenuOpen", "Boolean", "false", "Menu")
    add_var(bp, "MenuIndex", "Integer", "0", "Menu")
    add_var(bp, "MasterVolumeIdx", "Integer", "10", "Menu")
    add_var(bp, "MouseSensIdx", "Integer", "3", "Menu")
    add_var(bp, "QualityIdx", "Integer", "3", "Menu")
    add_var(bp, "TeleportIdx", "Integer", "0", "Menu")

    # Editable scene & asset refs
    add_var(bp, "EnvCtrl", f"{BP_PATH}/BP_EnvironmentController Object Reference", None, "Refs", editable=True)
    add_var(bp, "WaterCtrl", f"{BP_PATH}/BP_PoolWaterController Object Reference", None, "Refs", editable=True)
    add_var(bp, "FlashlightActor", "SpotLight Object Reference", None, "Refs", editable=True)
    add_var(bp, "PhotoPPV", "PostProcessVolume Object Reference", None, "Refs", editable=True)
    add_var(bp, "MasterSoundMix", "SoundMix Object Reference", None, "Refs", editable=True)
    add_var(bp, "MasterSoundClass", "SoundClass Object Reference", None, "Refs", editable=True)
    add_var(bp, "ClickSound", "SoundBase Object Reference", None, "Refs", editable=True)

    # Internal state
    add_var(bp, "PlayerCtrl", "PlayerController Object Reference", None, "State")
    add_var(bp, "PlayerChar", "Character Object Reference", None, "State")
    add_var(bp, "CamComp", "CameraComponent Object Reference", None, "State")
    add_var(bp, "CurFOV", "Float", "90.0", "State")
    add_var(bp, "CurDoFWeight", "Float", "0.0", "State")
    add_var(bp, "BaseYawScale", "Float", "2.5", "State")
    add_var(bp, "BasePitchScale", "Float", "-2.5", "State")
    add_var(bp, "bBaseScalesSaved", "Boolean", "false", "State")

    bpt.compile_blueprint(bp, False)
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property("MasterSoundMix", master_mix)
    master_sc = editor_lib.load_asset("/Engine/EngineSounds/Master")
    if master_sc is not None:
        cdo.set_editor_property("MasterSoundClass", master_sc)
    if audio_map.get("step_tile"):
        cdo.set_editor_property("ClickSound", audio_map["step_tile"])

    ev_graph = bel.find_event_graph(bp)
    gb = GraphBuilder(bp, ev_graph)
    bge = unreal.BlueprintGraphEditor.get_graph_editor(ev_graph)

    # ---------------- BEGIN PLAY ----------------
    ev_bp = gb.event("ReceiveBeginPlay", 0, -520)
    get_pc = gb.node("GameplayStatics.GetPlayerController", 220, -340)
    gb.set_val(get_pc, "PlayerIndex", "0")
    s_pc = gb.set_var("PlayerCtrl", 280, -520)
    gb.link(get_pc, "ReturnValue", s_pc, "PlayerCtrl")

    get_ch = gb.node("GameplayStatics.GetPlayerCharacter", 500, -340)
    gb.set_val(get_ch, "PlayerIndex", "0")
    s_ch = gb.set_var("PlayerChar", 540, -520)
    gb.link(get_ch, "ReturnValue", s_ch, "PlayerChar")

    # Push master sound mix
    g_smx = gb.get_var("MasterSoundMix", 780, -340)
    push_smx = gb.node("GameplayStatics.PushSoundMixModifier", 840, -520)
    gb.link(g_smx, "MasterSoundMix", push_smx, "InSoundMixModifier")

    # Ensure flashlight starts hidden
    g_fl0 = gb.get_var("FlashlightActor", 1080, -340)
    iv_fl0 = gb.node("KismetSystemLibrary.IsValid", 1280, -340)
    gb.link(g_fl0, "FlashlightActor", iv_fl0, "Object")
    br_fl0 = gb.node("|IfThenElse", 1280, -520)
    gb.link(iv_fl0, None, br_fl0, "Condition")
    flc0 = gb.node("SpotLight.SpotLightComponent", 1500, -340)
    gb.link(g_fl0, "FlashlightActor", flc0, "self")
    vis0 = gb.node("SceneComponent.SetVisibility", 1560, -520)
    gb.link(flc0, "SpotLightComponent", vis0, "self")
    gb.set_val(vis0, "bNewVisibility", "false")
    gb.set_val(vis0, "bPropagateToChildren", "false")
    gb.flow(ev_bp, s_pc, s_ch, push_smx, br_fl0)
    gb.link(br_fl0, "then", vis0, None)

    # ---------------- TICK ----------------
    ev_tk = gb.event("ReceiveTick", 0, 0)
    dt = (ev_tk, "DeltaSeconds")

    g_pctrl = gb.get_var("PlayerCtrl", 0, 180)
    iv_pctrl = gb.node("KismetSystemLibrary.IsValid", 180, 180)
    gb.link(g_pctrl, "PlayerCtrl", iv_pctrl, "Object")
    br_ok = gb.node("|IfThenElse", 220, 0)
    gb.link(ev_tk, "then", br_ok, None)
    gb.link(iv_pctrl, None, br_ok, "Condition")

    # Fallback cache PC
    get_pc_tk = gb.node("GameplayStatics.GetPlayerController", 220, 320)
    gb.set_val(get_pc_tk, "PlayerIndex", "0")
    s_pc_tk = gb.set_var("PlayerCtrl", 440, 260)
    gb.link(get_pc_tk, "ReturnValue", s_pc_tk, "PlayerCtrl")
    gb.link(br_ok, "else", s_pc_tk, None)

    # Lazy-save base yaw/pitch scales once
    g_bss = gb.get_var("bBaseScalesSaved", 440, -140)
    not_bss = gb.node("KismetMathLibrary.Not_PreBool", 600, -140)
    gb.link(g_bss, "bBaseScalesSaved", not_bss, "A")
    br_bss = gb.node("|IfThenElse", 500, 0)
    gb.link(br_ok, "then", br_bss, None)
    gb.link(not_bss, None, br_bss, "Condition")
    g_byaw = gb.node("PlayerController.GetDeprecatedInputYawScale", 680, -240)
    gb.link(g_pctrl, "PlayerCtrl", g_byaw, "self")
    g_bpit = gb.node("PlayerController.GetDeprecatedInputPitchScale", 680, -310)
    gb.link(g_pctrl, "PlayerCtrl", g_bpit, "self")
    s_byaw = gb.set_var("BaseYawScale", 760, -120)
    gb.link(g_byaw, "ReturnValue", s_byaw, "BaseYawScale")
    s_bpit = gb.set_var("BasePitchScale", 980, -120)
    gb.link(g_bpit, "ReturnValue", s_bpit, "BasePitchScale")
    s_bss = gb.set_var("bBaseScalesSaved", 1200, -120)
    gb.set_val(s_bss, "bBaseScalesSaved", "true")
    gb.link(br_bss, "then", s_byaw, None)
    gb.flow(s_byaw, s_bpit, s_bss)

    # Lazy-cache PlayerChar & CamComp
    g_ch = gb.get_var("PlayerChar", 1420, 180)
    iv_ch = gb.node("KismetSystemLibrary.IsValid", 1580, 180)
    gb.link(g_ch, "PlayerChar", iv_ch, "Object")
    g_cam = gb.get_var("CamComp", 1420, 260)
    iv_cam = gb.node("KismetSystemLibrary.IsValid", 1580, 260)
    gb.link(g_cam, "CamComp", iv_cam, "Object")
    ch_ok = gb.math_op("KismetMathLibrary.BooleanAND", (iv_ch, None), (iv_cam, None), 1740, 220)
    not_ch_ok = gb.node("KismetMathLibrary.Not_PreBool", 1880, 220)
    gb.link(ch_ok, None, not_ch_ok, "A")
    br_cc = gb.node("|IfThenElse", 1480, 0)
    gb.link(br_bss, "else", br_cc, None)
    gb.link(s_bss, None, br_cc, None)
    gb.link(not_ch_ok, None, br_cc, "Condition")

    get_ch2 = gb.node("GameplayStatics.GetPlayerCharacter", 1720, -260)
    gb.set_val(get_ch2, "PlayerIndex", "0")
    iv_ch2 = gb.node("KismetSystemLibrary.IsValid", 1940, -260)
    gb.link(get_ch2, "ReturnValue", iv_ch2, "Object")
    br_ch2 = gb.node("|IfThenElse", 1760, -140)
    gb.link(br_cc, "then", br_ch2, None)
    gb.link(iv_ch2, None, br_ch2, "Condition")
    s_ch2 = gb.set_var("PlayerChar", 2000, -140)
    gb.link(get_ch2, "ReturnValue", s_ch2, "PlayerChar")
    get_cm2 = gb.node("Actor.GetComponentByClass", 2220, -280)
    gb.link(s_ch2, "Output_Get", get_cm2, "self")
    gb.set_val(get_cm2, "ComponentClass", "/Script/Engine.CameraComponent")
    cast_cm = gb.node("cast CameraComponent", 2260, -140)
    gb.link(get_cm2, None, cast_cm, "Object")
    cm_out_pin = str(pin_lib.get_pin_name(bel.list_output_pins(cast_cm)[2]))
    s_cm2 = gb.set_var("CamComp", 2520, -140)
    gb.link(cast_cm, cm_out_pin, s_cm2, "CamComp")
    gb.link(br_ch2, "then", s_ch2, None)
    gb.flow(s_ch2, cast_cm, s_cm2)

    seq = gb.node("|ExecutionSequence", 2820, 0)
    bge.add_node_pin(seq)  # then_2
    bge.add_node_pin(seq)  # then_3
    bge.add_node_pin(seq)  # then_4
    gb.link(br_cc, "else", seq, None)
    gb.link(br_ch2, "else", seq, None)
    gb.link(cast_cm, "CastFailed", seq, None)
    gb.link(s_cm2, None, seq, None)

    def key_just(kname, x, y):
        n = gb.node("PlayerController.WasInputKeyJustPressed", x, y)
        gb.link(g_pctrl, "PlayerCtrl", n, "self")
        gb.set_val(n, "Key", kname)
        return n

    def key_down(kname, x, y):
        n = gb.node("PlayerController.IsInputKeyDown", x, y)
        gb.link(g_pctrl, "PlayerCtrl", n, "self")
        gb.set_val(n, "Key", kname)
        return n

    g_mopen = gb.get_var("bMenuOpen", 2820, 260)
    not_mopen = gb.node("KismetMathLibrary.Not_PreBool", 3000, 260)
    gb.link(g_mopen, "bMenuOpen", not_mopen, "A")
    g_env = gb.get_var("EnvCtrl", 2820, 340)
    g_wc = gb.get_var("WaterCtrl", 2820, 420)
    env_pfx = f"{BP_PATH}/BP_EnvironmentController"
    wc_pfx = f"{BP_PATH}/BP_PoolWaterController"

    # Helper to apply a new bMenuOpen bool across self, EnvCtrl, WaterCtrl, and PlayerCtrl input locks
    def build_set_menu(exec_in_node, exec_in_pin, bool_src, x, y):
        s_mo = gb.set_var("bMenuOpen", x, y)
        if isinstance(bool_src, bool):
            gb.set_val(s_mo, "bMenuOpen", "true" if bool_src else "false")
        else:
            gb.link(bool_src[0], bool_src[1], s_mo, "bMenuOpen")
        gb.link(exec_in_node, exec_in_pin, s_mo, None)

        set_im = gb.node("Controller.SetIgnoreMoveInput", x + 220, y)
        gb.link(g_pctrl, "PlayerCtrl", set_im, "self")
        gb.link(s_mo, "Output_Get", set_im, "bNewMoveInput")
        set_il = gb.node("Controller.SetIgnoreLookInput", x + 460, y)
        gb.link(g_pctrl, "PlayerCtrl", set_il, "self")
        gb.link(s_mo, "Output_Get", set_il, "bNewLookInput")

        iv_e = gb.node("KismetSystemLibrary.IsValid", x + 700, y + 120)
        gb.link(g_env, "EnvCtrl", iv_e, "Object")
        br_e = gb.node("|IfThenElse", x + 700, y)
        gb.link(iv_e, None, br_e, "Condition")
        s_em = gb.set_var("bMenuOpen", x + 920, y - 40, prefix=env_pfx)
        gb.link(g_env, "EnvCtrl", s_em, "self")
        gb.link(s_mo, "Output_Get", s_em, "bMenuOpen")

        iv_w = gb.node("KismetSystemLibrary.IsValid", x + 1140, y + 120)
        gb.link(g_wc, "WaterCtrl", iv_w, "Object")
        br_w = gb.node("|IfThenElse", x + 1140, y)
        gb.link(iv_w, None, br_w, "Condition")
        s_wm = gb.set_var("bMenuOpen", x + 1360, y - 40, prefix=wc_pfx)
        gb.link(g_wc, "WaterCtrl", s_wm, "self")
        gb.link(s_mo, "Output_Get", s_wm, "bMenuOpen")

        gb.flow(s_mo, set_im, set_il, br_e)
        gb.link(br_e, "then", s_em, None)
        gb.link(s_em, None, br_w, None)
        gb.link(br_e, "else", br_w, None)
        gb.link(br_w, "then", s_wm, None)
        return [(s_wm, None), (br_w, "else")]

    # ---- SEQ 0: Toggle Settings Menu (Escape / Tab) ----
    k_esc = key_just("Escape", 3120, -180)
    k_tab = key_just("Tab", 3120, -260)
    tog_key = gb.math_op("KismetMathLibrary.BooleanOR", (k_esc, "ReturnValue"), (k_tab, "ReturnValue"), 3340, -220)
    br_tog = gb.node("|IfThenElse", 3460, -180)
    gb.link(seq, "then_0", br_tog, None)
    gb.link(tog_key, None, br_tog, "Condition")
    build_set_menu(br_tog, "then", (not_mopen, None), 3720, -180)

    # ---- SEQ 1: Menu Navigation when bMenuOpen == True ----
    br_min = gb.node("|IfThenElse", 3120, 420)
    gb.link(seq, "then_1", br_min, None)
    gb.link(g_mopen, "bMenuOpen", br_min, "Condition")

    k_up = key_just("Up", 3120, 620)
    k_w = key_just("W", 3120, 700)
    m_up = gb.math_op("KismetMathLibrary.BooleanOR", (k_up, "ReturnValue"), (k_w, "ReturnValue"), 3340, 660)
    k_dn = key_just("Down", 3120, 780)
    k_s = key_just("S", 3120, 860)
    m_dn = gb.math_op("KismetMathLibrary.BooleanOR", (k_dn, "ReturnValue"), (k_s, "ReturnValue"), 3340, 820)
    k_lt = key_just("Left", 3120, 940)
    k_a = key_just("A", 3120, 1020)
    m_lt = gb.math_op("KismetMathLibrary.BooleanOR", (k_lt, "ReturnValue"), (k_a, "ReturnValue"), 3340, 980)
    k_rt = key_just("Right", 3120, 1100)
    k_d = key_just("D", 3120, 1180)
    m_rt = gb.math_op("KismetMathLibrary.BooleanOR", (k_rt, "ReturnValue"), (k_d, "ReturnValue"), 3340, 1140)
    k_ent = key_just("Enter", 3120, 1260)

    g_mi = gb.get_var("MenuIndex", 3400, 560)
    br_up = gb.node("|IfThenElse", 3560, 420)
    gb.link(br_min, "then", br_up, None)
    gb.link(m_up, None, br_up, "Condition")
    up_add = gb.math_op("KismetMathLibrary.Add_IntInt", (g_mi, "MenuIndex"), 8, 3760, 560)
    up_mod = gb.math_op("KismetMathLibrary.Percent_IntInt", (up_add, None), 9, 3920, 560)
    s_mi_u = gb.set_var("MenuIndex", 3800, 380)
    gb.link(up_mod, None, s_mi_u, "MenuIndex")
    gb.link(br_up, "then", s_mi_u, None)

    br_dn = gb.node("|IfThenElse", 4040, 420)
    gb.link(br_up, "else", br_dn, None)
    gb.link(s_mi_u, None, br_dn, None)
    gb.link(m_dn, None, br_dn, "Condition")
    dn_add = gb.math_op("KismetMathLibrary.Add_IntInt", (g_mi, "MenuIndex"), 1, 4220, 560)
    dn_mod = gb.math_op("KismetMathLibrary.Percent_IntInt", (dn_add, None), 9, 4380, 560)
    s_mi_d = gb.set_var("MenuIndex", 4280, 380)
    gb.link(dn_mod, None, s_mi_d, "MenuIndex")
    gb.link(br_dn, "then", s_mi_d, None)

    # Action delta (-1 left, +1 right)
    d_lt = gb.node("KismetMathLibrary.SelectFloat", 3620, 980)
    gb.set_val(d_lt, "A", "-1.0")
    gb.set_val(d_lt, "B", "0.0")
    gb.link(m_lt, None, d_lt, "bPickA")
    d_rt = gb.node("KismetMathLibrary.SelectFloat", 3620, 1100)
    gb.set_val(d_rt, "A", "1.0")
    gb.set_val(d_rt, "B", "0.0")
    gb.link(m_rt, None, d_rt, "bPickA")
    lr_any = gb.math_op("KismetMathLibrary.BooleanOR", (m_lt, None), (m_rt, None), 3620, 1200)
    # Integer delta (-1 left, +1 right) via SelectInt
    s_i_lt = gb.node("KismetMathLibrary.SelectInt", 3820, 1080)
    gb.set_val(s_i_lt, "A", "-1")
    gb.set_val(s_i_lt, "B", "0")
    gb.link(m_lt, None, s_i_lt, "bPickA")
    delta_i = gb.node("KismetMathLibrary.SelectInt", 3980, 1080)
    gb.set_val(delta_i, "A", "1")
    gb.link(s_i_lt, None, delta_i, "B")
    gb.link(m_rt, None, delta_i, "bPickA")
    any_act = gb.math_op("KismetMathLibrary.BooleanOR", (lr_any, None), (k_ent, "ReturnValue"), 3980, 1220)

    br_act = gb.node("|IfThenElse", 4560, 420)
    gb.link(br_dn, "else", br_act, None)
    gb.link(s_mi_d, None, br_act, None)
    gb.link(any_act, None, br_act, "Condition")

    sw_row = gb.node("|SwitchInteger", 4820, 420)
    gb.link(br_act, "then", sw_row, None)
    gb.link(g_mi, "MenuIndex", sw_row, "Selection")
    for _ in range(9):
        bge.add_node_pin(sw_row)

    # Row 0: RESUME (Enter)
    br_r0 = gb.node("|IfThenElse", 5140, 260)
    gb.link(sw_row, "0", br_r0, None)
    gb.link(k_ent, "ReturnValue", br_r0, "Condition")
    build_set_menu(br_r0, "then", False, 5400, 260)

    # Row 1: TIME PRESET (Left/Right)
    iv_e1 = gb.node("KismetSystemLibrary.IsValid", 5140, 560)
    gb.link(g_env, "EnvCtrl", iv_e1, "Object")
    ok_r1 = gb.math_op("KismetMathLibrary.BooleanAND", (lr_any, None), (iv_e1, None), 5320, 560)
    br_r1 = gb.node("|IfThenElse", 5140, 460)
    gb.link(sw_row, "1", br_r1, None)
    gb.link(ok_r1, None, br_r1, "Condition")
    g_tp1 = gb.get_var("TimePresetIndex", 5400, 580, prefix=env_pfx)
    gb.link(g_env, "EnvCtrl", g_tp1, "self")
    tp_a = gb.math_op("KismetMathLibrary.Add_IntInt", (g_tp1, "TimePresetIndex"), (delta_i, None), 5600, 580)
    tp_a4 = gb.math_op("KismetMathLibrary.Add_IntInt", (tp_a, None), 4, 5740, 580)
    tp_m4 = gb.math_op("KismetMathLibrary.Percent_IntInt", (tp_a4, None), 4, 5880, 580)
    s_tp1 = gb.set_var("TimePresetIndex", 5420, 440, prefix=env_pfx)
    gb.link(g_env, "EnvCtrl", s_tp1, "self")
    gb.link(tp_m4, None, s_tp1, "TimePresetIndex")
    t_hr1 = env._sel4_float(gb, (s_tp1, "Output_Get"), 6.0, 13.5, 18.0, 23.5, 5680, 660)
    s_tt1 = gb.set_var("TargetTimeOfDay", 5680, 440, prefix=env_pfx)
    gb.link(g_env, "EnvCtrl", s_tt1, "self")
    gb.link(t_hr1, None, s_tt1, "TargetTimeOfDay")
    s_ul1 = gb.set_var("bUsingTimePresetLerp", 5940, 440, prefix=env_pfx)
    gb.link(g_env, "EnvCtrl", s_ul1, "self")
    gb.set_val(s_ul1, "bUsingTimePresetLerp", "true")
    s_au1 = gb.set_var("bAutoCycleTime", 6200, 440, prefix=env_pfx)
    gb.link(g_env, "EnvCtrl", s_au1, "self")
    gb.set_val(s_au1, "bAutoCycleTime", "false")
    gb.link(br_r1, "then", s_tp1, None)
    gb.flow(s_tp1, s_tt1, s_ul1, s_au1)

    # Row 2: WEATHER (Left/Right)
    br_r2 = gb.node("|IfThenElse", 5140, 880)
    gb.link(sw_row, "2", br_r2, None)
    gb.link(ok_r1, None, br_r2, "Condition")
    g_wi2 = gb.get_var("WeatherIndex", 5400, 980, prefix=env_pfx)
    gb.link(g_env, "EnvCtrl", g_wi2, "self")
    wi_a = gb.math_op("KismetMathLibrary.Add_IntInt", (g_wi2, "WeatherIndex"), (delta_i, None), 5600, 980)
    wi_a4 = gb.math_op("KismetMathLibrary.Add_IntInt", (wi_a, None), 4, 5740, 980)
    wi_m4 = gb.math_op("KismetMathLibrary.Percent_IntInt", (wi_a4, None), 4, 5880, 980)
    s_wi2 = gb.set_var("WeatherIndex", 5420, 860, prefix=env_pfx)
    gb.link(g_env, "EnvCtrl", s_wi2, "self")
    gb.link(wi_m4, None, s_wi2, "WeatherIndex")
    gb.link(br_r2, "then", s_wi2, None)

    # Row 3: MASTER VOLUME (Left/Right, 0..10)
    br_r3 = gb.node("|IfThenElse", 5140, 1140)
    gb.link(sw_row, "3", br_r3, None)
    gb.link(lr_any, None, br_r3, "Condition")
    g_vi3 = gb.get_var("MasterVolumeIdx", 5400, 1260)
    vi_a = gb.math_op("KismetMathLibrary.Add_IntInt", (g_vi3, "MasterVolumeIdx"), (delta_i, None), 5580, 1260)
    vi_cl = gb.node("KismetMathLibrary.Clamp", 5740, 1260)
    gb.link(vi_a, None, vi_cl, "Value")
    gb.set_val(vi_cl, "Min", "0")
    gb.set_val(vi_cl, "Max", "10")
    s_vi3 = gb.set_var("MasterVolumeIdx", 5420, 1120)
    gb.link(vi_cl, None, s_vi3, "MasterVolumeIdx")
    vi_f = gb.node("KismetMathLibrary.Conv_IntToDouble", 5900, 1260)
    gb.link(s_vi3, "Output_Get", vi_f, "InInt")
    vol_mul = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (vi_f, None), 0.1, 6060, 1260)
    vol_safe = gb.math_op("KismetMathLibrary.FMax", (vol_mul, None), 0.0001, 6220, 1260)
    g_msc = gb.get_var("MasterSoundClass", 6220, 1340)
    set_smx = gb.node("GameplayStatics.SetSoundMixClassOverride", 5720, 1120)
    gb.link(g_smx, "MasterSoundMix", set_smx, "InSoundMixModifier")
    gb.link(g_msc, "MasterSoundClass", set_smx, "InSoundClass")
    gb.link(vol_safe, None, set_smx, "Volume")
    gb.set_val(set_smx, "Pitch", "1.0")
    gb.set_val(set_smx, "FadeInTime", "0.08")
    gb.set_val(set_smx, "bApplyToChildren", "true")
    gb.link(br_r3, "then", s_vi3, None)
    gb.flow(s_vi3, set_smx)

    # Row 4: MOUSE SENS (Left/Right, 0..8 -> 0.4x..2.0x)
    br_r4 = gb.node("|IfThenElse", 5140, 1480)
    gb.link(sw_row, "4", br_r4, None)
    gb.link(lr_any, None, br_r4, "Condition")
    g_si4 = gb.get_var("MouseSensIdx", 5400, 1600)
    si_a = gb.math_op("KismetMathLibrary.Add_IntInt", (g_si4, "MouseSensIdx"), (delta_i, None), 5580, 1600)
    si_cl = gb.node("KismetMathLibrary.Clamp", 5740, 1600)
    gb.link(si_a, None, si_cl, "Value")
    gb.set_val(si_cl, "Min", "0")
    gb.set_val(si_cl, "Max", "8")
    s_si4 = gb.set_var("MouseSensIdx", 5420, 1460)
    gb.link(si_cl, None, s_si4, "MouseSensIdx")
    si_f = gb.node("KismetMathLibrary.Conv_IntToDouble", 5900, 1600)
    gb.link(s_si4, "Output_Get", si_f, "InInt")
    s_m1 = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (si_f, None), 0.2, 6060, 1600)
    s_mult = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (s_m1, None), 0.4, 6220, 1600)
    g_by4 = gb.get_var("BaseYawScale", 6220, 1680)
    g_bp4 = gb.get_var("BasePitchScale", 6220, 1740)
    new_y = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_by4, "BaseYawScale"), (s_mult, None), 6380, 1640)
    new_p = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_bp4, "BasePitchScale"), (s_mult, None), 6380, 1720)
    set_y4 = gb.node("PlayerController.SetDeprecatedInputYawScale", 5700, 1460)
    gb.link(g_pctrl, "PlayerCtrl", set_y4, "self")
    gb.link(new_y, None, set_y4, "NewValue")
    set_p4 = gb.node("PlayerController.SetDeprecatedInputPitchScale", 5980, 1460)
    gb.link(g_pctrl, "PlayerCtrl", set_p4, "self")
    gb.link(new_p, None, set_p4, "NewValue")
    gb.link(br_r4, "then", s_si4, None)
    gb.flow(s_si4, set_y4, set_p4)

    # Row 5: CAMERA BOB (Left/Right/Enter)
    iv_w5 = gb.node("KismetSystemLibrary.IsValid", 5140, 1900)
    gb.link(g_wc, "WaterCtrl", iv_w5, "Object")
    br_r5 = gb.node("|IfThenElse", 5140, 1800)
    gb.link(sw_row, "5", br_r5, None)
    gb.link(iv_w5, None, br_r5, "Condition")
    g_cb5 = gb.get_var("bCameraBobEnabled", 5400, 1900, prefix=wc_pfx)
    gb.link(g_wc, "WaterCtrl", g_cb5, "self")
    not_cb5 = gb.node("KismetMathLibrary.Not_PreBool", 5600, 1900)
    gb.link(g_cb5, "bCameraBobEnabled", not_cb5, "A")
    s_cb5 = gb.set_var("bCameraBobEnabled", 5420, 1780, prefix=wc_pfx)
    gb.link(g_wc, "WaterCtrl", s_cb5, "self")
    gb.link(not_cb5, None, s_cb5, "bCameraBobEnabled")
    gb.link(br_r5, "then", s_cb5, None)

    # Row 6: QUALITY (Left/Right, 0..3 -> LOW/MED/HIGH/EPIC)
    br_r6 = gb.node("|IfThenElse", 5140, 2060)
    gb.link(sw_row, "6", br_r6, None)
    gb.link(lr_any, None, br_r6, "Condition")
    g_qi6 = gb.get_var("QualityIdx", 5400, 2180)
    qi_a = gb.math_op("KismetMathLibrary.Add_IntInt", (g_qi6, "QualityIdx"), (delta_i, None), 5580, 2180)
    qi_cl = gb.node("KismetMathLibrary.Clamp", 5740, 2180)
    gb.link(qi_a, None, qi_cl, "Value")
    gb.set_val(qi_cl, "Min", "0")
    gb.set_val(qi_cl, "Max", "3")
    s_qi6 = gb.set_var("QualityIdx", 5420, 2040)
    gb.link(qi_cl, None, s_qi6, "QualityIdx")
    gus = gb.node("GameUserSettings.GetGameUserSettings", 5700, 2180)
    set_ql = gb.node("GameUserSettings.SetOverallScalabilityLevel", 5700, 2040)
    gb.link(gus, "ReturnValue", set_ql, "self")
    gb.link(s_qi6, "Output_Get", set_ql, "Value")
    app_ql = gb.node("GameUserSettings.ApplyNonResolutionSettings", 5980, 2040)
    gb.link(gus, "ReturnValue", app_ql, "self")
    gb.link(br_r6, "then", s_qi6, None)
    gb.flow(s_qi6, gus, set_ql, app_ql)

    # Row 7: TELEPORT (Left/Right selects room 0..6, Enter warps + fades + closes menu)
    g_ti7 = gb.get_var("TeleportIdx", 5140, 2500)
    br_r7_lr = gb.node("|IfThenElse", 5140, 2360)
    gb.link(sw_row, "7", br_r7_lr, None)
    gb.link(lr_any, None, br_r7_lr, "Condition")
    ti_a = gb.math_op("KismetMathLibrary.Add_IntInt", (g_ti7, "TeleportIdx"), (delta_i, None), 5400, 2500)
    ti_a7 = gb.math_op("KismetMathLibrary.Add_IntInt", (ti_a, None), 7, 5540, 2500)
    ti_m7 = gb.math_op("KismetMathLibrary.Percent_IntInt", (ti_a7, None), 7, 5680, 2500)
    s_ti7 = gb.set_var("TeleportIdx", 5420, 2340)
    gb.link(ti_m7, None, s_ti7, "TeleportIdx")
    gb.link(br_r7_lr, "then", s_ti7, None)

    tp_ok = gb.math_op("KismetMathLibrary.BooleanAND", (k_ent, "ReturnValue"), (iv_ch, None), 5400, 2660)
    br_r7_go = gb.node("|IfThenElse", 5420, 2540)
    gb.link(br_r7_lr, "else", br_r7_go, None)
    gb.link(tp_ok, None, br_r7_go, "Condition")

    tp_locs = [
        (-440.0, 440.0, 125.0),
        (0.0, -1180.0, 125.0),
        (920.0, 0.0, 125.0),
        (-240.0, 840.0, 155.0),
        (-970.0, 0.0, 148.0),
        (760.0, -640.0, 658.0),
        (-1050.0, 1520.0, 155.0),
    ]
    tp_yaws = [-45.0, -90.0, 0.0, 65.0, 180.0, -140.0, 180.0]
    dst_vec = _sel7_vec(gb, (g_ti7, "TeleportIdx"), tp_locs, 5700, 2680)
    dst_yaw = _sel7_yaw(gb, (g_ti7, "TeleportIdx"), tp_yaws, 6220, 2680)
    mk_trot = gb.node("KismetMathLibrary.MakeRotator", 6540, 2740)
    gb.link(dst_yaw, None, mk_trot, "Yaw")

    stop_v7 = gb.node("Character.LaunchCharacter", 5700, 2520)
    gb.link(g_ch, "PlayerChar", stop_v7, "self")
    gb.set_val(stop_v7, "LaunchVelocity", "(X=0.0,Y=0.0,Z=0.0)")
    gb.set_val(stop_v7, "bXYOverride", "true")
    gb.set_val(stop_v7, "bZOverride", "true")
    warp_7 = gb.node("Actor.K2_SetActorLocation", 5960, 2520)
    gb.link(g_ch, "PlayerChar", warp_7, "self")
    gb.link(dst_vec, None, warp_7, "NewLocation")
    gb.set_val(warp_7, "bSweep", "false")
    gb.set_val(warp_7, "bTeleport", "true")
    srot_7 = gb.node("Controller.SetControlRotation", 6220, 2520)
    gb.link(g_pctrl, "PlayerCtrl", srot_7, "self")
    gb.link(mk_trot, None, srot_7, "NewRotation")
    get_pcm = gb.node("GameplayStatics.GetPlayerCameraManager", 6480, 2640)
    gb.set_val(get_pcm, "PlayerIndex", "0")
    fade_7 = gb.node("PlayerCameraManager.StartCameraFade", 6520, 2500)
    gb.link(get_pcm, "ReturnValue", fade_7, "self")
    gb.set_val(fade_7, "FromAlpha", "1.0")
    gb.set_val(fade_7, "ToAlpha", "0.0")
    gb.set_val(fade_7, "Duration", "0.55")
    gb.set_val(fade_7, "Color", "(R=0.04,G=0.07,B=0.10,A=1.0)")
    gb.set_val(fade_7, "bShouldFadeAudio", "false")
    gb.set_val(fade_7, "bHoldWhenFinished", "false")
    gb.link(br_r7_go, "then", stop_v7, None)
    gb.flow(stop_v7, warp_7, srot_7, fade_7)
    build_set_menu(fade_7, None, False, 6820, 2500)

    # Row 8: QUIT GAME (Enter)
    br_r8 = gb.node("|IfThenElse", 5140, 3180)
    gb.link(sw_row, "8", br_r8, None)
    gb.link(k_ent, "ReturnValue", br_r8, "Condition")
    quit_n = gb.node("KismetSystemLibrary.QuitGame", 5420, 3180)
    gb.link(g_pctrl, "PlayerCtrl", quit_n, "SpecificPlayer")
    gb.set_val(quit_n, "QuitPreference", "Quit")
    gb.set_val(quit_n, "bIgnorePlatformRestrictions", "false")
    gb.link(br_r8, "then", quit_n, None)

    # ---- SEQ 2: Gameplay Hotkeys (F=Flashlight, C=Photo Mode, Q/E/Z/H in Photo Mode) ----
    br_gp = gb.node("|IfThenElse", 3120, 1520)
    gb.link(seq, "then_2", br_gp, None)
    gb.link(not_mopen, None, br_gp, "Condition")

    k_f = key_just("F", 3120, 1680)
    br_f = gb.node("|IfThenElse", 3360, 1520)
    gb.link(br_gp, "then", br_f, None)
    gb.link(k_f, "ReturnValue", br_f, "Condition")

    g_fl_on = gb.get_var("bFlashlightOn", 3360, 1780)
    not_fl = gb.node("KismetMathLibrary.Not_PreBool", 3540, 1780)
    gb.link(g_fl_on, "bFlashlightOn", not_fl, "A")
    s_fl_on = gb.set_var("bFlashlightOn", 3620, 1460)
    gb.link(not_fl, None, s_fl_on, "bFlashlightOn")

    g_fl_act = gb.get_var("FlashlightActor", 3860, 1780)
    iv_fl = gb.node("KismetSystemLibrary.IsValid", 4040, 1780)
    gb.link(g_fl_act, "FlashlightActor", iv_fl, "Object")
    br_fl_v = gb.node("|IfThenElse", 3860, 1460)
    gb.link(iv_fl, None, br_fl_v, "Condition")
    flc = gb.node("SpotLight.SpotLightComponent", 4080, 1660)
    gb.link(g_fl_act, "FlashlightActor", flc, "self")
    vis_fl = gb.node("SceneComponent.SetVisibility", 4120, 1440)
    gb.link(flc, "SpotLightComponent", vis_fl, "self")
    gb.link(s_fl_on, "Output_Get", vis_fl, "bNewVisibility")
    gb.set_val(vis_fl, "bPropagateToChildren", "false")

    g_clk = gb.get_var("ClickSound", 4360, 1660)
    ps_clk = gb.node("GameplayStatics.PlaySound2D", 4400, 1440)
    gb.link(g_clk, "ClickSound", ps_clk, "Sound")
    gb.set_val(ps_clk, "VolumeMultiplier", "0.22")
    gb.set_val(ps_clk, "PitchMultiplier", "1.85")
    gb.link(br_f, "then", s_fl_on, None)
    gb.flow(s_fl_on, br_fl_v)
    gb.link(br_fl_v, "then", vis_fl, None)
    gb.link(vis_fl, None, ps_clk, None)
    gb.link(br_fl_v, "else", ps_clk, None)

    # C: Toggle Photo Mode
    k_c = key_just("C", 3620, 1900)
    br_c = gb.node("|IfThenElse", 3860, 1640)
    gb.link(br_f, "else", br_c, None)
    gb.link(ps_clk, None, br_c, None)
    gb.link(k_c, "ReturnValue", br_c, "Condition")
    g_pm = gb.get_var("bPhotoMode", 3860, 1980)
    not_pm = gb.node("KismetMathLibrary.Not_PreBool", 4040, 1980)
    gb.link(g_pm, "bPhotoMode", not_pm, "A")
    s_pm = gb.set_var("bPhotoMode", 4120, 1620)
    gb.link(not_pm, None, s_pm, "bPhotoMode")
    s_ph_r = gb.set_var("bShowPhotoHint", 4360, 1620)
    gb.set_val(s_ph_r, "bShowPhotoHint", "true")
    gb.link(br_c, "then", s_pm, None)
    gb.flow(s_pm, s_ph_r)

    # Inside Photo Mode: Q/E FOV, Z DoF toggle, H clean toggle
    br_in_pm = gb.node("|IfThenElse", 4360, 1860)
    gb.link(br_c, "else", br_in_pm, None)
    gb.link(s_ph_r, None, br_in_pm, None)
    gb.link(g_pm, "bPhotoMode", br_in_pm, "Condition")

    k_q = key_down("Q", 4360, 2060)
    k_e = key_down("E", 4360, 2140)
    q_r = gb.node("KismetMathLibrary.SelectFloat", 4560, 2060)
    gb.set_val(q_r, "A", "-35.0")
    gb.set_val(q_r, "B", "0.0")
    gb.link(k_q, "ReturnValue", q_r, "bPickA")
    e_r = gb.node("KismetMathLibrary.SelectFloat", 4560, 2140)
    gb.set_val(e_r, "A", "35.0")
    gb.set_val(e_r, "B", "0.0")
    gb.link(k_e, "ReturnValue", e_r, "bPickA")
    fov_rate = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (q_r, None), (e_r, None), 4720, 2100)
    fov_dt = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (fov_rate, None), dt, 4880, 2100)
    g_pfov = gb.get_var("PhotoFOV", 4880, 2200)
    fov_raw = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_pfov, "PhotoFOV"), (fov_dt, None), 5040, 2140)
    fov_cl = gb.node("KismetMathLibrary.FClamp", 5200, 2140)
    gb.link(fov_raw, None, fov_cl, "Value")
    gb.set_val(fov_cl, "Min", "35.0")
    gb.set_val(fov_cl, "Max", "110.0")
    s_pfov = gb.set_var("PhotoFOV", 4640, 1840)
    gb.link(fov_cl, None, s_pfov, "PhotoFOV")

    k_z = key_just("Z", 4640, 1980)
    br_z = gb.node("|IfThenElse", 4880, 1840)
    gb.link(k_z, "ReturnValue", br_z, "Condition")
    g_dof = gb.get_var("bPhotoDoF", 4880, 1980)
    not_dof = gb.node("KismetMathLibrary.Not_PreBool", 5060, 1980)
    gb.link(g_dof, "bPhotoDoF", not_dof, "A")
    s_dof = gb.set_var("bPhotoDoF", 5140, 1800)
    gb.link(not_dof, None, s_dof, "bPhotoDoF")

    k_hp = key_just("H", 5140, 1980)
    br_hp = gb.node("|IfThenElse", 5400, 1840)
    gb.link(k_hp, "ReturnValue", br_hp, "Condition")
    g_phint = gb.get_var("bShowPhotoHint", 5400, 1980)
    not_ph = gb.node("KismetMathLibrary.Not_PreBool", 5580, 1980)
    gb.link(g_phint, "bShowPhotoHint", not_ph, "A")
    s_phint = gb.set_var("bShowPhotoHint", 5660, 1800)
    gb.link(not_ph, None, s_phint, "bShowPhotoHint")

    gb.link(br_in_pm, "then", s_pfov, None)
    gb.flow(s_pfov, br_z)
    gb.link(br_z, "then", s_dof, None)
    gb.link(s_dof, None, br_hp, None)
    gb.link(br_z, "else", br_hp, None)
    gb.link(br_hp, "then", s_phint, None)

    # ---- SEQ 3: Flashlight Smooth Handheld Tracking ----
    fl_trk_ok = gb.math_op("KismetMathLibrary.BooleanAND", (g_fl_on, "bFlashlightOn"), (iv_fl, None), 3120, 2400)
    fl_trk_ok2 = gb.math_op("KismetMathLibrary.BooleanAND", (fl_trk_ok, None), (iv_cam, None), 3300, 2400)
    br_ft = gb.node("|IfThenElse", 3120, 2280)
    gb.link(seq, "then_3", br_ft, None)
    gb.link(fl_trk_ok2, None, br_ft, "Condition")

    cloc = gb.node("SceneComponent.K2_GetComponentLocation", 3400, 2480)
    gb.link(g_cam, "CamComp", cloc, "self")
    crot = gb.node("SceneComponent.K2_GetComponentRotation", 3400, 2560)
    gb.link(g_cam, "CamComp", crot, "self")
    cfwd = gb.node("SceneComponent.GetForwardVector", 3400, 2640)
    gb.link(g_cam, "CamComp", cfwd, "self")
    crgt = gb.node("SceneComponent.GetRightVector", 3400, 2720)
    gb.link(g_cam, "CamComp", crgt, "self")

    f_off = gb.math_op("KismetMathLibrary.Multiply_VectorFloat", (cfwd, None), 18.0, 3640, 2640)
    r_off = gb.math_op("KismetMathLibrary.Multiply_VectorFloat", (crgt, None), 12.0, 3640, 2720)
    d_off = gb.node("KismetMathLibrary.MakeVector", 3640, 2800)
    gb.set_val(d_off, "Z", "-8.0")
    t1 = gb.math_op("KismetMathLibrary.Add_VectorVector", (cloc, None), (f_off, None), 3860, 2560)
    t2 = gb.math_op("KismetMathLibrary.Add_VectorVector", (t1, None), (r_off, None), 4020, 2600)
    fl_pos = gb.math_op("KismetMathLibrary.Add_VectorVector", (t2, None), (d_off, None), 4180, 2640)

    fl_rot_cur = gb.node("Actor.K2_GetActorRotation", 3640, 2880)
    gb.link(g_fl_act, "FlashlightActor", fl_rot_cur, "self")
    ri_fl = gb.node("KismetMathLibrary.RInterpTo", 3920, 2820)
    gb.link(fl_rot_cur, "ReturnValue", ri_fl, "Current")
    gb.link(crot, "ReturnValue", ri_fl, "Target")
    gb.link(dt[0], dt[1], ri_fl, "DeltaTime")
    gb.set_val(ri_fl, "InterpSpeed", "16.0")

    mv_fl = gb.node("Actor.K2_SetActorLocationAndRotation", 3640, 2280)
    gb.link(g_fl_act, "FlashlightActor", mv_fl, "self")
    gb.link(fl_pos, None, mv_fl, "NewLocation")
    gb.link(ri_fl, "ReturnValue", mv_fl, "NewRotation")
    gb.set_val(mv_fl, "bSweep", "false")
    gb.set_val(mv_fl, "bTeleport", "true")
    gb.link(br_ft, "then", mv_fl, None)

    # ---- SEQ 4: Smooth Photo Mode FOV & Cinematic DoF Blend ----
    fov_tgt = gb.node("KismetMathLibrary.SelectFloat", 3120, 3140)
    gb.link(g_pfov, "PhotoFOV", fov_tgt, "A")
    gb.set_val(fov_tgt, "B", "90.0")
    gb.link(g_pm, "bPhotoMode", fov_tgt, "bPickA")
    g_cfov = gb.get_var("CurFOV", 3120, 3220)
    fi_fov = gb.node("KismetMathLibrary.FInterpTo", 3320, 3160)
    gb.link(g_cfov, "CurFOV", fi_fov, "Current")
    gb.link(fov_tgt, None, fi_fov, "Target")
    gb.link(dt[0], dt[1], fi_fov, "DeltaTime")
    gb.set_val(fi_fov, "InterpSpeed", "8.0")
    s_cfov = gb.set_var("CurFOV", 3120, 3000)
    gb.link(fi_fov, None, s_cfov, "CurFOV")
    gb.link(seq, "then_4", s_cfov, None)

    br_fcam = gb.node("|IfThenElse", 3380, 3000)
    gb.link(s_cfov, None, br_fcam, None)
    gb.link(iv_cam, None, br_fcam, "Condition")
    set_fov = gb.node("CameraComponent.SetFieldOfView", 3640, 2980)
    gb.link(g_cam, "CamComp", set_fov, "self")
    gb.link(s_cfov, "Output_Get", set_fov, "InFieldOfView")
    gb.link(br_fcam, "then", set_fov, None)

    dof_on = gb.math_op("KismetMathLibrary.BooleanAND", (g_pm, "bPhotoMode"), (g_dof, "bPhotoDoF"), 3640, 3220)
    dof_tgt = gb.node("KismetMathLibrary.SelectFloat", 3820, 3220)
    gb.set_val(dof_tgt, "A", "1.0")
    gb.set_val(dof_tgt, "B", "0.0")
    gb.link(dof_on, None, dof_tgt, "bPickA")
    g_cdof = gb.get_var("CurDoFWeight", 3820, 3300)
    fi_dof = gb.node("KismetMathLibrary.FInterpTo", 4000, 3240)
    gb.link(g_cdof, "CurDoFWeight", fi_dof, "Current")
    gb.link(dof_tgt, None, fi_dof, "Target")
    gb.link(dt[0], dt[1], fi_dof, "DeltaTime")
    gb.set_val(fi_dof, "InterpSpeed", "6.0")
    s_cdof = gb.set_var("CurDoFWeight", 3920, 3000)
    gb.link(fi_dof, None, s_cdof, "CurDoFWeight")
    gb.link(set_fov, None, s_cdof, None)
    gb.link(br_fcam, "else", s_cdof, None)

    g_ppv = gb.get_var("PhotoPPV", 4180, 3200)
    iv_ppv = gb.node("KismetSystemLibrary.IsValid", 4360, 3200)
    gb.link(g_ppv, "PhotoPPV", iv_ppv, "Object")
    br_ppv = gb.node("|IfThenElse", 4200, 3000)
    gb.link(s_cdof, None, br_ppv, None)
    gb.link(iv_ppv, None, br_ppv, "Condition")
    set_bw = gb.node("set PostProcessVolume.BlendWeight", 4480, 2980)
    gb.link(g_ppv, "PhotoPPV", set_bw, "self")
    gb.link(s_cdof, "Output_Get", set_bw, "BlendWeight")
    gb.link(br_ppv, "then", set_bw, None)

    compile_and_save_bp(bp)
    return bp

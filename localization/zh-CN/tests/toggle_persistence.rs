#![allow(clippy::unwrap_used, clippy::expect_used)]
mod common;

use serde_json::json;
use spartanport_launcher::ui::app::{self, Message};
use spartanport_launcher::ui::persist;

const CHEATS: [&str; 8] = [
    "cheat_health",
    "cheat_magic",
    "cheat_item",
    "cheat_rage",
    "cheat_orbs",
    "cheat_very_hard",
    "cheat_double_jumps",
    "auto_qte",
];

#[test]
fn explicitly_closing_health_bars_overrides_an_in_game_change() {
    let dir = tempfile::tempdir().unwrap();
    let ini = dir.path().join("spartanport.ini");
    std::fs::write(
        &ini,
        "enemy_health_bar=0\nboss_health_bar=0\nfps_limit=60\n",
    )
    .unwrap();
    let mut state = common::state(dir.path());
    // The in-game menu writes these while the launcher is still open.
    std::fs::write(
        &ini,
        "enemy_health_bar=1\nboss_health_bar=1\nfps_limit=91\n",
    )
    .unwrap();
    for key in ["enemy_health_bar", "boss_health_bar"] {
        let _ = app::update(&mut state, Message::Set(key.into(), json!(true)));
        let _ = app::update(&mut state, Message::Set(key.into(), json!(false)));
    }
    persist::collect(&mut state).unwrap();
    let saved = std::fs::read_to_string(ini).unwrap();
    assert!(
        saved.contains("enemy_health_bar=0\n"),
        "an explicit Off reverted to On: {saved}"
    );
    assert!(
        saved.contains("boss_health_bar=0\n"),
        "boss bar did not stay Off: {saved}"
    );
    assert!(
        saved.contains("fps_limit=91\n"),
        "an unrelated game setting was overwritten"
    );
}

#[test]
fn turn_off_all_cheats_overrides_stale_launcher_values() {
    let dir = tempfile::tempdir().unwrap();
    let ini = dir.path().join("spartanport.ini");
    let flags = |on| {
        CHEATS
            .iter()
            .map(|key| format!("{key}={on}\n"))
            .collect::<String>()
    };
    std::fs::write(&ini, flags(0)).unwrap();
    let mut state = common::state(dir.path());
    std::fs::write(&ini, flags(1) + "damage_dealt=7.000\nfps_limit=91\n").unwrap();
    let _ = app::update(&mut state, Message::CheatsOff);
    assert!(
        persist::dirty(&state),
        "explicit Cheats Off was discarded because the launcher's old values were already Off"
    );
    persist::collect(&mut state).unwrap();
    let saved = std::fs::read_to_string(ini).unwrap();
    for key in CHEATS {
        assert!(
            saved.contains(&format!("{key}=0\n")),
            "{key} switched back on: {saved}"
        );
    }
    assert!(
        saved.contains("damage_dealt=1.000\n"),
        "the old multiplier remained active"
    );
    assert!(
        saved.contains("fps_limit=91\n"),
        "an unrelated game setting was overwritten"
    );
}

#[test]
fn reading_back_the_game_keeps_unrelated_pending_launcher_edits() {
    let dir = tempfile::tempdir().unwrap();
    let ini = dir.path().join("spartanport.ini");
    std::fs::write(&ini, "enemy_health_bar=1\ncheat_health=1\nfps_limit=60\n").unwrap();
    let mut state = common::state(dir.path());
    let _ = app::update(&mut state, Message::Set("fps_limit".into(), json!("144")));
    std::fs::write(&ini, "enemy_health_bar=0\ncheat_health=0\nfps_limit=60\n").unwrap();
    let _ = persist::refresh_game_ini(&mut state);
    assert!(!state.store.flag("enemy_health_bar") && !state.store.flag("cheat_health"));
    assert_eq!(state.store.text("fps_limit"), "144");
    assert!(persist::dirty(&state));
    persist::collect(&mut state).unwrap();
    let saved = std::fs::read_to_string(ini).unwrap();
    assert!(
        saved.contains("enemy_health_bar=0\n")
            && saved.contains("cheat_health=0\n")
            && saved.contains("fps_limit=144\n")
    );
}

#[test]
fn a_saved_explicit_off_does_not_erase_later_game_changes() {
    let dir = tempfile::tempdir().unwrap();
    let ini = dir.path().join("spartanport.ini");
    std::fs::write(&ini, "cheat_health=1\n").unwrap();
    let mut state = common::state(dir.path());
    let _ = app::update(
        &mut state,
        Message::Set("cheat_health".into(), json!(false)),
    );
    persist::collect(&mut state).unwrap();
    assert!(!persist::dirty(&state));
    std::fs::write(&ini, "cheat_health=1\n").unwrap();
    persist::collect(&mut state).unwrap();
    assert!(state.store.flag("cheat_health"));
}

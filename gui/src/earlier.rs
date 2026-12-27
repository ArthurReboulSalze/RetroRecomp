//! The exes made one per disc of a game before its discs were one game (a PlayStation game converted before 1.15.7): the row's
//! « Keep both » or « Replace » in its menu, and « Remove » or « Keep » once the line has converted it. The converter finds them, takes
//! disc 1's name on « Replace » and removes them on « Remove » (to the Recycle Bin, for good on a drive without one, which the
//! question says as « Delete game » does), their saves kept (ui_bridge_earlier.py); this file asks and words the answers.

use crate::app::{Action, App, Ui};
use crate::extras::XAct;
use crate::extras_app::XPending;
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::overlay::{Choice, Dialog, Item, Overlay};

/// The row menu's choice, when its game was converted one exe per disc before (`earlier` of op_row_info).
pub(crate) fn earlier_items(ui: &Ui, info: &Json, free: bool) -> Vec<Item> {
    if info.get("earlier").arr().is_empty() {
        return Vec::new();
    }
    let replace = info.get("replace_earlier").bool();
    let radio = |label: String, checked: bool, replace: bool| Item::Radio { label, checked, enabled: true,
                                                                           action: Action::Extra(XAct::EarlierReplace(replace)) };
    vec![Item::Cascade { label: ui.tr("earlier_exes"), enabled: free,
                         items: vec![radio(ui.tr("earlier_keep_both"), !replace, false), radio(ui.tr("earlier_replace"), replace, true)] }]
}

/// The question after the line: these disc exes (« • name » lines) of these rows, Remove or Keep (Keep by default). `trash`: they all
/// have a Recycle Bin; else « Delete game »'s warning that the deletion is final.
pub(crate) fn earlier_dialog(ui: &Ui, keys: Vec<String>, names: &[String], trash: bool) -> Dialog {
    let notice = ui.strings.f("earlier_notice", &[("names", Arg::S(names.join("\n")))]);
    let message = format!("{notice}\n\n{}", ui.tr(if trash { "delete_game_trash" } else { "delete_game_final" }));
    let choices = vec![
        Choice { label: ui.tr("earlier_remove"), note: String::new(), primary: false, action: Action::Extra(XAct::EarlierRemove(keys)) },
        Choice { label: ui.tr("earlier_keep"), note: String::new(), primary: true, action: Action::None },
    ];
    Dialog::new("Retro-Recomp".into(), message, choices, Action::None)
}

impl App {

    pub(crate) fn earlier_replace(&mut self, replace: bool) {
        let keys = self.ui.queue.selected_keys();
        let [key] = &keys[..] else { return };
        let fields = obj([("key", key.clone().into()), ("replace", replace.into())]);
        self.request("set_earlier", fields, crate::app::Pending::Ignore);
    }

    /// Once a line has converted them: the disc exes still beside the games, asked once (Remove or Keep, Keep by default).
    pub(crate) fn earlier_notice(&mut self) {
        if self.ui.overlay.is_some() {
            return;                         // asked after the next line instead, never over another question
        }
        let mut keys = Vec::new();
        let mut names = Vec::new();
        let mut trash = true;
        for row in &self.ui.queue.rows {
            let earlier = row.result.get("earlier").arr();
            // row.status is the display key (created, created_look…): the result says whether it converted
            if row.result.get("status").str() != "success" || earlier.is_empty() || self.ui.extras.earlier_asked.contains(&row.key) {
                continue;
            }
            keys.push(row.key.clone());
            trash &= earlier.iter().all(|part| { let flag = part.get("trash"); flag.is_null() || flag.bool() });
            names.extend(earlier.iter().map(|part| {
                let name = std::path::Path::new(part.get("executable").str()).file_name().map(|name| name.to_string_lossy().into_owned());
                format!("• {}", name.unwrap_or_default())
            }));
        }
        if keys.is_empty() {
            return;
        }
        self.ui.extras.earlier_asked.extend(keys.iter().cloned());
        let dialog = earlier_dialog(&self.ui, keys, &names, trash);
        self.ui.overlay = Some(Overlay::Dialog(dialog));
    }

    pub(crate) fn earlier_remove(&mut self, keys: Vec<String>) {
        let fields = obj([("keys", Json::Arr(keys.into_iter().map(Json::from).collect()))]);
        self.x_request("remove_earlier", fields, XPending::EarlierRemove);
    }

    /// What « Remove » did: nothing to say when they all went (the log names them); otherwise why they stayed.
    pub(crate) fn earlier_removed(&mut self, answer: &Json, error: Option<String>) {
        let ui = &self.ui;
        let kept: Vec<String> = answer.get("kept").arr().iter().map(|name| format!("• {}", name.str())).collect();
        let message = if let Some(error) = error {
            error
        } else if !kept.is_empty() {
            ui.strings.f("earlier_kept", &[("names", Arg::S(kept.join("\n")))])
        } else {
            return;
        };
        if let Some(dialog) = Dialog::notice("Retro-Recomp".into(), message, ui.tr("dialog_ok")) {
            self.ui.overlay = Some(Overlay::Dialog(dialog));
        }
    }
}

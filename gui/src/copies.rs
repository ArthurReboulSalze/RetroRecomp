//! « Other copies of these games »: before a batch starts, the exes the player made of games it converts again (`Sonic - Copie.exe`),
//! asked about once (Arthur, 22 December 2026). Keep them or remove them, for this batch only; the exes the converter named itself
//! are replaced without a question. This file draws the question; what a batch does with the answer is the converter's.

use crate::overlay::Choice;
use crate::sheet::{Sheet, SheetRow, Tone};

/// One of the player's copies: its file and the machine of its game, as the queue names it.
pub(crate) struct Copy {
    pub path: String,
    pub machine: String,
}

/// The card's words, in English until Arthur has seen the card; then they join the interface's strings.
fn words(count: usize) -> (&'static str, String, &'static str, [&'static str; 2]) {
    let note = "Remove: deleted for good once the new game is made. Saves stay.";
    match count {
        1 => ("Another copy of this game", "You also have this copy of a game about to be converted again.".into(), note, ["Remove it", "Keep it"]),
        _ => ("Other copies of these games", format!("You also have these {count} copies of games about to be converted again."), note,
              ["Remove them", "Keep them"]),
    }
}

/// The card: each copy by its file's name and its machine, its whole path while the pointer is on it. Keep is the gold button, and
/// what Enter, Escape and a click outside the card do: a file goes on a press of « Remove » only.
pub(crate) fn sheet(copies: &[Copy], remove: crate::app::Action, keep: crate::app::Action) -> Sheet {
    let (title, message, note, [remove_label, keep_label]) = words(copies.len());
    let name = |path: &str| path.rsplit(['/', '\\']).next().unwrap_or(path).to_string();
    let rows = copies.iter().map(|copy| SheetRow { cells: vec![name(&copy.path), copy.machine.clone()], tick: None, indent: false }).collect();
    let choices = vec![Choice { label: remove_label.into(), note: String::new(), primary: false, action: remove },
                       Choice { label: keep_label.into(), note: String::new(), primary: true, action: keep.clone() }];
    let mut sheet = Sheet::new(title.into(), message, rows, choices, keep);
    sheet.tips = copies.iter().map(|copy| copy.path.clone()).collect();
    sheet.notes = vec![(note.into(), Tone::Muted)];
    sheet
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::app::Action;
    use crate::overlay::Outcome;
    use winit::keyboard::{Key, NamedKey};

    #[test]
    fn only_a_press_of_remove_removes() {
        let copies = |count: usize| (0..count).map(|index| Copy { path: format!("D:\\Games\\Mega Drive\\Sonic {index}.exe"), machine: "Mega Drive".into() })
            .collect::<Vec<_>>();
        // the two actions stand in for the converter's answers
        let mut card = sheet(&copies(40), Action::RemoveSelected, Action::None);
        assert!(card.rows[3].cells[0] == "Sonic 3.exe" && card.tips[3].starts_with("D:\\"), "the name in the list, the path in its tip");
        assert!(matches!(card.key(&Key::Named(NamedKey::Escape)), Outcome::Act(Action::None)));
        let pressed = |outcome: Outcome| match outcome {
            Outcome::Act(Action::Sheet(action, _)) => matches!(*action, Action::RemoveSelected),
            _ => panic!("a button answers"),
        };
        assert!(!pressed(card.key(&Key::Named(NamedKey::Enter))), "Enter keeps them");
        card.key(&Key::Named(NamedKey::Tab));
        assert!(pressed(card.key(&Key::Named(NamedKey::Enter))));
        assert!(sheet(&copies(1), Action::None, Action::None).buttons.iter().all(|choice| choice.label.ends_with(" it")));
    }
}

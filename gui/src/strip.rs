//! The toolbar's download strip (Arthur, 16 December 2026): every download that runs in the background (the paths database,
//! the build tools, the software update) shows here, in the free room of the toolbar row between its two groups of buttons,
//! never as a card over the window: a line of text, a slim bar under it (moving to and fro while the size is unknown) and a
//! small × that cancels it. The window stays in the player's hands meanwhile; two at once show the first and « +1 ». It always
//! shows while a job runs, at the least window width too (Arthur, 16 December 2026): its words are shortened with an ellipsis when a
//! long language needs it, never its bar, its figures or its ×.

use crate::app::Ui;
use crate::gfx::Rect;
use crate::paint::Paint;
use crate::text::Style;

/// Its gap from each group, and its widest.
pub const APART: f32 = 22.0;
pub const WIDEST: f32 = 520.0;

/// One download: whose it is, its words, its figures (« 12 / 40 MB », or nothing), how far it is (None: not known), and
/// whether its × can stop it.
#[derive(Clone, Debug, PartialEq)]
pub struct Item {
    pub tag: &'static str,
    pub text: String,
    pub detail: String,
    pub share: Option<f32>,
    pub cancel: bool,
}

/// The downloads' tags: the paths database, the build tools, the software update.
pub const BASE: &str = "base";
pub const TOOLS: &str = "tools";
pub const UPDATE: &str = "update";

/// The downloads under way, the first shown.
#[derive(Clone, Debug, Default)]
pub struct Strip {
    pub items: Vec<Item>,
}

impl Strip {
    /// This download's state now: in its place when it is under way, else after the others.
    pub fn set(&mut self, item: Item) {
        match self.items.iter_mut().find(|known| known.tag == item.tag) {
            Some(known) => *known = item,
            None => self.items.push(item),
        }
    }

    pub fn remove(&mut self, tag: &str) {
        self.items.retain(|item| item.tag != tag);
    }

    pub fn has(&self, tag: &str) -> bool {
        self.items.iter().any(|item| item.tag == tag)
    }

    /// The line shown: the first that its × can stop, else the first (review of 16 December 2026: the build tools, which
    /// have none, never hide the × of a download that has one; each × reached in turn).
    pub fn shown(&self) -> Option<&Item> {
        self.items.iter().find(|item| item.cancel).or(self.items.first())
    }

    /// A bar without a size moves: the window draws again this often while one shows.
    pub fn moving(&self) -> bool {
        self.shown().is_some_and(|item| item.share.is_none())
    }
}

/// « 12,3 / 40,0 MB »: what came and the whole, one decimal each, the unit of the whole once.
pub fn figures(strings: &crate::i18n::Strings, language: &str, done: f64, total: f64) -> String {
    let (unit, key) = if total >= 1024.0 * 1_048_576.0 { (1024.0 * 1_048_576.0, "size_gigabytes") } else { (1_048_576.0, "size_megabytes") };
    let number = |bytes: f64| {
        let text = format!("{:.1}", bytes / unit);
        if matches!(language, "fr" | "it" | "es" | "de" | "ru") { text.replace('.', ",") } else { text }
    };
    let value = format!("{} / {}", number(done), number(total));
    if strings.has(key) { strings.f(key, &[("value", crate::i18n::Arg::S(value))]) } else { value }
}

/// Where the strip goes between the toolbar's two groups (`left` ends one, `right` starts the other): the gap, at most WIDEST.
/// None only when the two groups touch (never at the window's least width).
pub fn place(s: crate::paint::Scale, left: i32, right: i32, top: i32, h: i32) -> Option<Rect> {
    let (apart, room) = (s.px(APART), right - left);
    let w = (room - 2 * apart).min(s.px(WIDEST));
    (w > 0).then(|| Rect::new(left + (room - w) / 2, top, w, h))
}

/// How a line fits its strip: the words as shown (shortened with an ellipsis when needed, possibly none), where the figures
/// start (they are never cut), the room the line and the bar take, and the « +1 » pill when another job waits.
pub struct Fit {
    pub words: String,
    pub figures_x: i32,
    pub room: i32,
    pub pill: Option<Rect>,
}
pub fn fit(p: &mut Paint, rect: Rect, item: &Item, more: usize) -> Fit {
    let cancel = cancel_box(p.s, rect);
    let mut room_right = if item.cancel { cancel.x - p.px(6.0) } else { rect.right() };
    let mut pill = None;
    if more > 0 {
        let style = Style::bold(p.s.pt(8.0));
        let w = p.text.width(&format!("+{more}"), style);
        let h = p.text.line_height(style);
        let at = Rect::new(room_right - w - p.px(10.0), rect.y + (rect.h - h - p.px(4.0)) / 2, w + p.px(10.0), h + p.px(4.0));
        room_right = at.x - p.px(8.0);
        pill = Some(at);
    }
    let style = p.ui(9.0);
    let room = (room_right - rect.x).max(0);
    let detail_w = if item.detail.is_empty() { 0 } else { p.text.width(&item.detail, style) };
    let gap = if detail_w > 0 { p.px(8.0) } else { 0 };
    let words = p.text.elide(&item.text, (room - detail_w - gap).max(0), style);
    let words_w = if words.is_empty() { 0 } else { p.text.width(&words, style) + gap };
    Fit { words, figures_x: rect.x + words_w, room, pill }
}

/// Its × (the hit box is the whole square).
pub fn cancel_box(s: crate::paint::Scale, rect: Rect) -> Rect {
    let size = s.px(20.0);
    Rect::new(rect.right() - size, rect.y + (rect.h - size) / 2, size, size)
}

pub fn paint(ui: &Ui, rect: Rect, p: &mut Paint, hover: bool) {
    let Some(item) = ui.strip.shown() else { return };
    let pal = p.pal;
    let cancel = cancel_box(p.s, rect);
    let more = ui.strip.items.len().saturating_sub(1);
    let line = fit(p, rect, item, more);
    // « +1 » left of the ×, when another waits
    if let Some(pill) = line.pill {
        let style = Style::bold(p.s.pt(8.0));
        p.c.round_rect(pill, pill.h / 2, crate::theme::mix(pal.background, pal.gold, 0.22));
        p.text.draw(p.c, &format!("+{more}"), pill.x + p.px(5.0), pill.y + p.px(2.0), style, pal.gold);
    }
    // the line: the words shortened first, the figures whole
    let style = p.ui(9.0);
    let line_h = p.text.line_height(style);
    let text_y = rect.y + p.px(3.0);
    let room = line.room;
    if !line.words.is_empty() {
        p.text.draw(p.c, &line.words, rect.x, text_y, style, pal.text);
    }
    if !item.detail.is_empty() {
        p.text.draw(p.c, &item.detail, line.figures_x, text_y, style, pal.muted);
    }
    // the bar under it, the width of the line's room
    let bar_h = p.px(3.0).max(2);
    let bar = Rect::new(rect.x, (text_y + line_h + p.px(5.0)).min(rect.bottom() - bar_h - p.px(2.0)), room, bar_h);
    p.c.round_rect(bar, bar_h / 2, pal.subtle_border);
    let (from, to) = match item.share {
        Some(share) => (0.0, share.clamp(0.0, 1.0)),
        None => {
            // a third of the bar going to and fro, two seconds a way
            let t = ui.clock.elapsed().as_secs_f32() / 2.0;
            let at = 1.0 - ((t % 2.0) - 1.0).abs();
            (at * 0.7, at * 0.7 + 0.3)
        }
    };
    let fill = Rect::new(bar.x + (bar.w as f32 * from) as i32, bar.y, ((bar.w as f32 * (to - from)).round() as i32).max(if to > from { bar_h } else { 0 }), bar_h);
    if fill.w > 0 {
        p.c.round_rect(fill, bar_h / 2, pal.gold);
    }
    // the ×
    if !item.cancel {
        return;
    }
    if hover {
        p.c.round_rect(cancel, p.px(4.0), pal.hover);
    }
    let colour = if hover { pal.gold_hover } else { pal.muted };
    let (cx, cy, arm) = (cancel.x as f32 + cancel.w as f32 / 2.0, cancel.y as f32 + cancel.h as f32 / 2.0, p.px(4.0) as f32);
    let width = (1.4 * p.s.0).max(1.0);
    p.c.line((cx - arm, cy - arm), (cx + arm, cy + arm), width, colour);
    p.c.line((cx + arm, cy - arm), (cx - arm, cy + arm), width, colour);
}

impl Ui {
    /// The downloaded update's question may be asked now: it waits, no line runs and no other card is open. Taken once.
    pub(crate) fn restart_due(&mut self) -> bool {
        if !self.extras.update_waiting || self.converting || self.overlay.is_some() {
            return false;
        }
        self.extras.update_waiting = false;
        true
    }

    /// The paths database's line (Arthur, 16 December 2026: « la même barre pour la database »; at a first start nothing showed).
    /// Every update of the base tells its steps (`prep` events: the Update button, Knowledge › Sync, a batch's preparation, a
    /// complete base or a difference): checking, downloading with its bar and « x / y MB », installing; its end, or the
    /// preparation's next step after a failure, takes it away. Checking alone shows nothing: a base already current says
    /// nothing (the Update button shows its line at once). After its × the steps still told show nothing until it ends.
    pub(crate) fn base_progress(&mut self, event: &crate::json::Json) {
        let stage = event.get("stage").opt_str().map(str::to_string);
        let step = match stage.as_deref() {
            Some("base_ask") => "base_progress_check",
            Some("base_plan" | "base_delta" | "base_full" | "base_follow") => "base_progress_download",
            Some("base_check" | "base_install") => "base_progress_install",
            _ => {
                self.strip.remove(BASE);
                if stage.is_none() {
                    self.extras.base_cancelled = false;
                }
                return;
            }
        };
        if self.extras.base_cancelled || !self.strip.has(BASE) && step == "base_progress_check" {
            return;
        }
        let (done, total) = (event.get("done").opt_num().unwrap_or(0.0), event.get("total").opt_num().unwrap_or(0.0));
        let share = match step {
            "base_progress_check" => None,
            _ if total > 0.0 => Some((done / total).clamp(0.0, 1.0) as f32),
            "base_progress_download" => Some(0.0),
            _ => None,
        };
        let detail = if step == "base_progress_download" && total > 0.0 { figures(&self.strings, &self.language, done, total) } else { String::new() };
        self.strip.set(Item { tag: BASE, text: self.tr(step), detail, share, cancel: true });
    }

    /// A software update's download starts: its line at once, and no « Restart » left waiting for the one it replaces (the
    /// converter removes that staged update now; re-review of 16 December 2026: the card came for an update that was gone).
    pub(crate) fn update_started(&mut self) {
        self.extras.update_waiting = false;
        self.update_progress(0.0, 0.0);
    }

    /// The download's bytes as the converter tells them (`update_progress`): only while its line is there, so a late event
    /// never brings back a line its × took away, nor one its answer ended.
    pub(crate) fn update_told(&mut self, done: f64, total: f64) {
        if self.strip.has(UPDATE) {
            self.update_progress(done, total);
        }
    }

    /// The software update's line: its bytes so far.
    pub(crate) fn update_progress(&mut self, done: f64, total: f64) {
        let version = self.extras.software.as_ref().map(|software| software.version.clone()).unwrap_or_default();
        let text = self.strings.f("downloading_update", &[("version", crate::i18n::Arg::S(version))]);
        let (share, detail) = if total > 0.0 { (Some((done / total).clamp(0.0, 1.0) as f32), figures(&self.strings, &self.language, done, total)) }
                              else { (Some(0.0), String::new()) };
        self.strip.set(Item { tag: UPDATE, text, detail, share, cancel: true });
    }

    /// The build tools' line (`tools_progress`): a named step without a size (unpacking, building the shared pieces), or a
    /// download with its bytes, or the packages' share. No ×: their install has no way back half-way.
    pub(crate) fn tools_progress(&mut self, event: &crate::json::Json) {
        let strings = &self.strings;
        let item = if let Some(step) = event.get("step").opt_str() {
            // a step, counted when it can be (unpacking the kit: its bytes), else a bar going to and fro
            let (done, total) = (event.get("done").num(), event.get("total").num());
            let (share, detail) = if total > 0.0 { (Some((done / total).clamp(0.0, 1.0) as f32), figures(strings, &self.language, done, total)) }
                                  else { (None, String::new()) };
            Item { tag: TOOLS, text: step.to_string(), detail, share, cancel: false }
        } else {
            let (label, done, total) = (event.get("label").str(), event.get("done").num(), event.get("total").num());
            let share = (total > 0.0).then(|| (done / total).clamp(0.0, 1.0) as f32);
            if matches!(label, "Download" | "Install") {
                let text = strings.t(if label == "Install" { "tools_step_packages" } else { "tools_step_fetch" });
                let detail = share.map_or(String::new(), |share| format!("{} %", (share * 100.0) as i64));
                Item { tag: TOOLS, text, detail, share, cancel: false }
            } else {
                let text = strings.f("tools_step_download", &[("name", crate::i18n::Arg::S(label.to_string()))]);
                let detail = if total > 0.0 { figures(strings, &self.language, done, total) } else { String::new() };
                Item { tag: TOOLS, text, detail, share, cancel: false }
            }
        };
        self.strip.set(item);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn item(tag: &'static str, share: Option<f32>) -> Item {
        Item { tag, text: tag.into(), detail: String::new(), share, cancel: true }
    }

    #[test]
    fn one_place_per_download_the_first_shown_and_the_narrow_bar_left_out() {
        let mut strip = Strip::default();
        strip.set(item("base", Some(0.1)));
        strip.set(item("tools", None));
        strip.set(item("base", Some(0.3)));
        assert_eq!(strip.items.len(), 2);
        assert_eq!(strip.shown(), Some(&item("base", Some(0.3))));
        assert!(!strip.moving());
        strip.remove("base");
        assert!(strip.moving() && strip.has("tools") && !strip.has("base"));
        // a line without a × never hides one that has it
        let mut tools_first = Strip::default();
        tools_first.set(Item { cancel: false, ..item("tools", None) });
        tools_first.set(item("update", Some(0.5)));
        assert_eq!(tools_first.shown().map(|item| item.tag), Some("update"));
        tools_first.remove("update");
        assert_eq!(tools_first.shown().map(|item| item.tag), Some("tools"));
        let s = crate::paint::Scale(1.0);
        assert!(place(s, 300, 900, 50, 34).is_some_and(|rect| rect.w == 520 && rect.x == 340));
        assert!(place(s, 300, 470, 50, 34).is_some_and(|rect| rect.w == 126), "narrow: still there, the gap's width");
        assert!(place(s, 300, 340, 50, 34).is_none(), "only when the groups touch");
    }

    fn told(ui: &mut Ui, stage: Option<&str>, counts: Option<(f64, f64)>) {
        use crate::json::Json;
        let mut fields = vec![("stage".to_string(), stage.map_or(Json::Null, Json::from))];
        if let Some((done, total)) = counts {
            fields.extend([("done".to_string(), Json::Num(done)), ("total".to_string(), Json::Num(total))]);
        }
        ui.base_progress(&Json::Obj(fields));
    }

    fn base(ui: &Ui) -> Option<(String, Option<f32>, String)> {
        ui.strip.items.iter().find(|item| item.tag == BASE).map(|item| (item.text.clone(), item.share, item.detail.clone()))
    }

    #[test]
    fn the_paths_database_shows_its_steps_with_a_bar_and_goes_at_its_end() {
        let mut ui = Ui::new();
        // a base already current: checking alone shows nothing
        told(&mut ui, Some("base_ask"), Some((0.0, 0.0)));
        told(&mut ui, None, None);
        assert!(ui.strip.items.is_empty());
        // a download: its line comes with it, its bar and « x / y », then installing, then it goes
        told(&mut ui, Some("base_ask"), Some((0.0, 0.0)));
        told(&mut ui, Some("base_plan"), Some((0.0, 4.0 * 1_048_576.0)));
        assert_eq!(base(&ui).map(|(text, share, _)| (text, share)), Some(("base_progress_download".into(), Some(0.0))));
        told(&mut ui, Some("base_full"), Some((1_048_576.0, 4.0 * 1_048_576.0)));
        let (text, share, detail) = base(&ui).unwrap();
        assert_eq!((text.as_str(), share), ("base_progress_download", Some(0.25)));
        assert!(detail.contains("1.0 / 4.0"), "{detail}");
        told(&mut ui, Some("base_check"), Some((3.0, 12.0)));
        assert_eq!(base(&ui).map(|(text, share, _)| (text, share)), Some(("base_progress_install".into(), Some(0.25))));
        told(&mut ui, Some("base_done"), Some((7.0, 4.0)));
        assert!(ui.strip.items.is_empty(), "its end takes it away");
        // a failure goes on to the preparation's next step: gone too
        told(&mut ui, Some("base_delta"), Some((10.0, 20.0)));
        assert!(base(&ui).is_some());
        told(&mut ui, Some("fetch"), Some((0.0, 3.0)));
        assert!(ui.strip.items.is_empty());
        // its ×: the steps still told show nothing until the update ends, then the next one has its line again
        told(&mut ui, Some("base_delta"), Some((10.0, 20.0)));
        ui.strip.remove(BASE);
        ui.extras.base_cancelled = true;
        told(&mut ui, Some("base_delta"), Some((15.0, 20.0)));
        assert!(ui.strip.items.is_empty());
        told(&mut ui, None, None);
        assert!(!ui.extras.base_cancelled);
    }

    #[test]
    fn a_new_download_forgets_the_restart_of_the_one_it_replaces_and_a_late_event_brings_no_line_back() {
        let mut ui = Ui::new();
        // the first update is ready while a line runs: its question waits
        ui.extras.update_waiting = true;
        ui.converting = true;
        // a second download starts (the converter removes the first staged one), then its × or a failure ends it
        ui.update_started();
        assert!(ui.strip.has(UPDATE) && !ui.extras.update_waiting);
        ui.strip.remove(UPDATE);
        ui.update_told(10.0, 100.0);
        assert!(!ui.strip.has(UPDATE), "a late event after the × brings nothing back");
        ui.converting = false;
        assert!(!ui.restart_due(), "no question for an update that is gone");
        // the chain of a line's end (line_done clears `converting`, next_wake asks restart_due): a ready update is asked once
        ui.extras.update_waiting = true;
        ui.converting = true;
        assert!(!ui.restart_due());
        ui.converting = false;
        assert!(ui.restart_due() && !ui.restart_due());
    }

    #[test]
    fn the_restart_question_waits_for_the_line_and_for_any_open_card() {
        let mut ui = Ui::new();
        assert!(!ui.restart_due(), "nothing downloaded");
        ui.extras.update_waiting = true;
        ui.converting = true;
        assert!(!ui.restart_due(), "a line runs");
        ui.converting = false;
        ui.overlay = Some(crate::overlay::Overlay::Dialog(crate::overlay::Dialog::new("t".into(), "a card being read".into(), Vec::new(),
                                                                                        crate::app::Action::None)));
        assert!(!ui.restart_due(), "a card is open: never replaced");
        ui.overlay = None;
        assert!(ui.restart_due() && !ui.restart_due(), "asked once");
    }

    /// Every translation of a strip line (the eight interface languages): the converter's own two, then the six locales.
    fn every_language(key: &str) -> Vec<String> {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut found = Vec::new();
        let i18n = std::fs::read_to_string(root.join("retrorecomp/i18n.py")).unwrap();
        let line = i18n.lines().find(|line| line.trim_start().starts_with(&format!("'{key}':"))).unwrap_or_else(|| panic!("{key}"));
        found.extend(line.split('\'').skip(3).step_by(2).take(2).map(str::to_string));
        for code in ["de", "es", "it", "ja", "ru", "zh"] {
            let text = std::fs::read_to_string(root.join(format!("assets/locales/{code}.json"))).unwrap();
            let json = crate::json::Json::parse(&text).unwrap();
            found.push(json.get("ui").get(key).str().to_string());
        }
        found.iter().map(|text| text.replace("{version}", "1.15.2").replace("{name}", "Retro-Anvil")).collect()
    }

    #[test]
    fn at_the_least_window_width_every_language_keeps_its_bar_figures_and_cross() {
        // Arthur, 16 December 2026: the strip always shows while a job runs; a long language shortens its words, never the rest
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = crate::text::Text::load(&assets, true).unwrap();
        let mut ui = Ui::new();
        ui.ready = true;
        let s = crate::paint::Scale(1.0);
        let l = crate::view::layout(&ui, &mut text, s, (1060, 530));
        let rect = l.strip.expect("the strip has its place at the least width");
        let mut pixels = vec![0u32; 1060 * 530];
        let mut canvas = crate::gfx::Canvas::new(&mut pixels, 1060, 530);
        let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut Default::default(), pal: crate::theme::Palette::named(""), s };
        let style = paint.ui(9.0);
        let detail = "1234,5 / 4567,8 Mo".to_string();          // the widest figures a download shows
        let mut lines: Vec<(&str, String)> = Vec::new();
        for key in ["base_progress_download", "base_progress_check", "base_progress_install", "downloading_update", "tools_step_unpack"] {
            lines.extend(every_language(key).into_iter().map(|words| (key, words)));
        }
        // and a line longer than any language has: the words are shortened, the rest stays
        lines.push(("longer", "Herunterladen der Pfadbasis und Installation der Pfadbasis, Prüfung der Pfadbasis…".to_string()));
        let mut shortened = false;
        {
            for (key, words) in lines {
                let item = Item { tag: BASE, text: words.clone(), detail: detail.clone(), share: Some(0.3), cancel: true };
                let line = fit(&mut paint, rect, &item, 1);       // « +1 » too: the narrowest line
                let figures_w = paint.text.width(&detail, style);
                let cross = cancel_box(s, rect);
                assert!(line.figures_x + figures_w <= rect.x + line.room, "{key} « {words} »: the figures are cut");
                assert!(line.pill.is_some_and(|pill| pill.right() <= cross.x && pill.x >= rect.x + line.room), "{key}: the pill or the cross is lost");
                assert!(cross.right() <= rect.right() && line.room > figures_w, "{key}: no bar");
                assert!(!line.words.is_empty(), "{key} « {words} »: no words at all");
                if line.words != words {
                    shortened = true;
                    assert!(line.words.ends_with('…') || line.words.ends_with("..."), "{key}: « {} » cut without an ellipsis", line.words);
                }
            }
        }
        assert!(shortened, "the longer line is shortened");
    }

    #[test]
    fn the_build_tools_and_the_update_share_the_strip_and_the_tools_have_no_cross() {
        use crate::json::Json;
        let mut ui = Ui::new();
        ui.update_progress(50.0 * 1_048_576.0, 100.0 * 1_048_576.0);
        ui.tools_progress(&Json::Obj(vec![("step".into(), "Unpacking Retro-Anvil…".into())]));
        assert_eq!(ui.strip.items.iter().map(|item| (item.tag, item.share, item.cancel)).collect::<Vec<_>>(),
                   [(UPDATE, Some(0.5), true), (TOOLS, None, false)]);
        // a counted step (Retro-Anvil's 417 MB unpack): its bar and « x / y MB », never a still line (review of spec/anvil-progress)
        ui.tools_progress(&Json::Obj(vec![("step".into(), "Unpacking Retro-Anvil…".into()), ("done".into(), Json::Num(104.25 * 1_048_576.0)),
                                           ("total".into(), Json::Num(417.0 * 1_048_576.0))]));
        assert_eq!((ui.strip.items[1].text.as_str(), ui.strip.items[1].share, ui.strip.items[1].detail.as_str()),
                   ("Unpacking Retro-Anvil…", Some(0.25), "104.2 / 417.0"), "a counted step has its bar and its figures");
        // the next step without a count goes back to a moving bar, and its figures go
        ui.tools_progress(&Json::Obj(vec![("step".into(), "Checking Retro-Anvil…".into())]));
        assert_eq!((ui.strip.items[1].share, ui.strip.items[1].detail.as_str()), (None, ""));
        // the SDL2 download (Windows): a label with its bytes
        ui.tools_progress(&Json::Obj(vec![("label".into(), "SDL2 (Retro-Anvil)".into()), ("done".into(), Json::Num(0.7 * 1_048_576.0)),
                                           ("total".into(), Json::Num(1.4 * 1_048_576.0))]));
        assert_eq!((ui.strip.items[1].share, ui.strip.items[1].detail.as_str()), (Some(0.5), "0.7 / 1.4"));
        ui.tools_progress(&Json::Obj(vec![("label".into(), "LLVM MinGW".into()), ("done".into(), Json::Num(1_048_576.0)),
                                           ("total".into(), Json::Num(2.0 * 1_048_576.0))]));
        assert_eq!(ui.strip.items[1].share, Some(0.5));
        assert_eq!(figures(&ui.strings, "fr", 12.3 * 1_048_576.0, 40.0 * 1_048_576.0), "12,3 / 40,0");
    }
}

//! The interface's words in the player's language: templates from the converter's catalogues (retrorecomp/interface_strings and
//! assets/locales, sent by the bridge), filled here. The fields are Python's: {name}, {name:g}, {name:.1f}, and {{ }}.

use std::collections::HashMap;

#[derive(Default, Clone)]
pub struct Strings {
    templates: HashMap<String, String>,
}

/// A value for a field: text, or a number formatted by the field's spec.
#[derive(Clone, Debug)]
pub enum Arg {
    S(String),
    N(f64),
}

impl From<&str> for Arg {
    fn from(text: &str) -> Arg {
        Arg::S(text.to_string())
    }
}
impl From<String> for Arg {
    fn from(text: String) -> Arg {
        Arg::S(text)
    }
}
impl From<usize> for Arg {
    fn from(value: usize) -> Arg {
        Arg::N(value as f64)
    }
}
impl From<i64> for Arg {
    fn from(value: i64) -> Arg {
        Arg::N(value as f64)
    }
}
impl From<f64> for Arg {
    fn from(value: f64) -> Arg {
        Arg::N(value)
    }
}

/// For the tests: the converter's English and French words as they are written, the text of every retrorecomp/interface_strings/strings_*.py.
#[cfg(test)]
pub fn converter_strings() -> String {
    let folder = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../retrorecomp/interface_strings");
    let mut files: Vec<_> = std::fs::read_dir(folder).unwrap().map(|entry| entry.unwrap().path())
        .filter(|path| path.file_name().unwrap().to_str().unwrap().starts_with("strings_") && path.extension().is_some_and(|kind| kind == "py"))
        .collect();
    files.sort();
    assert!(!files.is_empty(), "retrorecomp/interface_strings");
    files.iter().map(|path| std::fs::read_to_string(path).unwrap()).collect()
}

impl Strings {
    /// For the tests: the repository's own words in `language`, read without the converter (English and French are Python's pairs, one a
    /// line; the others are JSON).
    #[cfg(test)]
    pub fn of_repository(language: &str) -> Strings {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut templates = HashMap::new();
        if language != "en" && language != "fr" {
            let file = std::fs::read_to_string(root.join(format!("assets/locales/{language}.json"))).unwrap();
            for (section, words) in crate::json::Json::parse(&file).unwrap().obj() {
                if !section.starts_with("runtime") {
                    templates.extend(words.obj().iter().map(|(key, value)| (key.clone(), value.str().to_string())));
                }
            }
            return Strings { templates };
        }
        // a Python string at the start of `text`: what it says, and what follows it
        fn literal(text: &str) -> Option<(String, &str)> {
            let quote = text.chars().next().filter(|c| matches!(c, '\'' | '"'))?;
            let (mut said, mut escaped) = (String::new(), false);
            for (at, c) in text.char_indices().skip(1) {
                match c {
                    'n' if escaped => said.push('\n'),
                    _ if escaped => said.push(c),
                    '\\' => { escaped = true; continue }
                    _ if c == quote => return Some((said, &text[at + 1..])),
                    _ => said.push(c),
                }
                escaped = false;
            }
            None
        }
        let (all, mut entry) = (converter_strings(), String::new());
        for line in all.lines() {
            // an entry over two lines: its French on the second
            entry.push_str(if entry.is_empty() { line.trim() } else { line.trim_start() });
            if entry.ends_with("',") || entry.ends_with("\",") {
                entry.push(' ');
                continue;
            }
            let line = std::mem::take(&mut entry);
            let pair = literal(&line).and_then(|(key, rest)| {
                let (english, rest) = literal(rest.strip_prefix(": (")?)?;
                let (french, _) = literal(rest.strip_prefix(',')?.trim_start())?;
                Some((key, if language == "fr" { french } else { english }))
            });
            templates.extend(pair);
        }
        Strings { templates }
    }

    pub fn set(&mut self, templates: HashMap<String, String>) {
        self.templates = templates;
    }

    pub fn is_empty(&self) -> bool {
        self.templates.is_empty()
    }

    pub fn has(&self, key: &str) -> bool {
        self.templates.contains_key(key)
    }

    /// The template of `key` (the key itself when the catalogue lacks it: visible, never a crash).
    pub fn raw<'a>(&'a self, key: &'a str) -> &'a str {
        self.templates.get(key).map_or(key, String::as_str)
    }

    pub fn t(&self, key: &str) -> String {
        format(self.raw(key), &[])
    }

    /// The template with its fields. A sentence that counts may have a second one for a count of one (`<key>_one`).
    pub fn f(&self, key: &str, args: &[(&str, Arg)]) -> String {
        if args.iter().any(|(name, value)| *name == "count" && matches!(value, Arg::N(count) if *count == 1.0)) {
            if let Some(one) = self.templates.get(&format!("{key}_one")) {
                return format(one, args);
            }
        }
        format(self.raw(key), args)
    }
}

fn number(value: f64, spec: &str) -> String {
    if let Some(digits) = spec.strip_prefix('.').and_then(|rest| rest.strip_suffix('f')) {
        return format!("{value:.*}", digits.parse().unwrap_or(6));
    }
    // `g` and no spec: integers without a fraction, others as short as they read (Python's str of a float)
    if value.fract() == 0.0 && value.abs() < 1e15 {
        format!("{}", value as i64)
    } else if spec == "g" {
        let text = format!("{value:.6}");
        text.trim_end_matches('0').trim_end_matches('.').to_string()
    } else {
        format!("{value}")
    }
}

pub fn format(template: &str, args: &[(&str, Arg)]) -> String {
    let mut out = String::with_capacity(template.len() + 16);
    let mut rest = template;
    while let Some(at) = rest.find(['{', '}']) {
        out.push_str(&rest[..at]);
        let tail = &rest[at..];
        if tail.starts_with("{{") || tail.starts_with("}}") {
            out.push(tail.as_bytes()[0] as char);
            rest = &tail[2..];
            continue;
        }
        if tail.starts_with('}') {
            out.push('}');
            rest = &tail[1..];
            continue;
        }
        let Some(end) = tail.find('}') else {
            out.push_str(tail);
            return out;
        };
        let field = &tail[1..end];
        let (name, spec) = field.split_once(':').unwrap_or((field, ""));
        match args.iter().find(|(key, _)| *key == name) {
            Some((_, Arg::S(text))) => out.push_str(text),
            Some((_, Arg::N(value))) => out.push_str(&number(*value, spec)),
            None => out.push_str(&tail[..=end]),
        }
        rest = &tail[end + 1..];
    }
    out.push_str(rest);
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_count_of_one_has_its_own_sentence_where_there_is_one() {
        let mut strings = Strings::default();
        strings.set([("games", "{count} games"), ("games_one", "{count} game"), ("paths", "{count} paths")].iter()
            .map(|(key, text)| (key.to_string(), text.to_string())).collect());
        assert_eq!(strings.f("games", &[("count", 1usize.into())]), "1 game");
        assert_eq!(strings.f("games", &[("count", 2usize.into())]), "2 games");
        assert_eq!(strings.f("paths", &[("count", 1usize.into())]), "1 paths");
    }

    #[test]
    fn python_fields() {
        assert_eq!(format("{count} ROMs, {kib:.1f} KiB, {p:g} %", &[("count", 3usize.into()), ("kib", 1.25.into()), ("p", 97.5.into())]),
                   "3 ROMs, 1.2 KiB, 97.5 %");
        assert_eq!(format("{{literal}} {missing}", &[]), "{literal} {missing}");
        assert_eq!(format("{n:g}", &[("n", 4.0.into())]), "4");
    }
}

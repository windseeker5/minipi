//! The little screen on the Pi (`mptool screen`), in a loop: the Minipass logo
//! opens out from the middle and the tagline types itself (8 s), then the customers
//! go by 5 per page (10 s a page), broken ones first in red, then a flip clock (20 s),
//! then the tide in Rimouski and the wind (8 s each, skipped while there's no internet).
//! Draws straight into the screen's framebuffer (/dev/fbN, 16-bit RGB565). The pictures are
//! laid out 240 px high; a taller screen (the 3.5", 480x320) gets them scaled up to fill it.

use crate::config::Config;
use crate::menu::age_hours;
use crate::monitor::Monitor;
use crate::status::Status;
use crate::weather::{self, Live};
use anyhow::{bail, Context, Result};
use chrono::{DateTime, Duration as Span, Local, Utc};
use fontdue::{Font, FontSettings, Metrics};
use std::cmp::Reverse;
use std::collections::HashMap;
use std::fs::File;
use std::io::{Seek, SeekFrom, Write};
use std::ops::Range;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// How long the logo stays up, its animation included.
const LOGO_TIME: f32 = 7.7;
/// How long each page of customers stays up.
const PAGE_TIME: Duration = Duration::from_secs(10);
const PER_PAGE: usize = 5;
/// How long the flip clock stays up, and how long one card takes to fall.
const CLOCK_TIME: f32 = 20.0;
const FLIP_TIME: f32 = 0.6;
/// Frames a second while the logo moves: about what the screen can show.
const FPS: f32 = 20.0;
/// How long the tide and the wind pages stay up.
const WEATHER_TIME: Duration = Duration::from_secs(8);
const TAGLINE: &str = "customer recovery system";
/// No finished backup for this long means a night was missed.
const STALE_HOURS: i64 = 26;
/// Site checks run every 15 minutes: older than this, they have stopped.
const CHECKS_STALE_MINUTES: i64 = 35;

/// The white logo, 225 px wide, RGBA. Made from
/// Marketing/brand/logo-spec/minipass-logo-white.svg (see assets/README.md).
const LOGO: &[u8] = include_bytes!("../assets/logo-225.rgba");
const LOGO_W: i32 = 225;
const SANS: &[u8] = include_bytes!("../assets/fonts/LiberationSans-Regular.ttf");
const BOLD: &[u8] = include_bytes!("../assets/fonts/LiberationSans-Bold.ttf");
const ICONS: &[u8] = include_bytes!("../assets/fonts/SymbolsNerdFont.ttf");

// Nerd Font icons (Material Design set).
const I_OK: char = '\u{F05E0}'; // check-circle
const I_BAD: char = '\u{F0159}'; // close-circle
const I_WARN: char = '\u{F0028}'; // alert-circle
const I_FILES: char = '\u{F0222}'; // file-multiple
const I_SIZE: char = '\u{F01BC}'; // database
const I_LOGIN: char = '\u{F059F}'; // web
const I_WIFI: char = '\u{F05A9}'; // wifi
const I_CABLE: char = '\u{F0200}'; // ethernet
const I_DRIVE: char = '\u{F02CA}'; // harddisk

// Same colors as the menu, on black: the dark parts of the screen then let the least light through.
type Rgb = (u8, u8, u8);
const BG: Rgb = (0, 0, 0);
const WHITE: Rgb = (255, 255, 255);
const FG: Rgb = (192, 202, 245);
const DIM: Rgb = (86, 95, 137);
const LINE: Rgb = (41, 46, 66);
const TRACK: Rgb = (36, 40, 59);
const BAR: Rgb = (122, 162, 247);
const OK: Rgb = (80, 220, 80);
const BAD: Rgb = (247, 118, 142);
const WARN: Rgb = (224, 175, 104);
// The flip clock: dark grey cards with white digits, like the Groundhog Day clock radio.
const CARD_TOP: Rgb = (46, 46, 46);
const CARD_BOTTOM: Rgb = (35, 35, 35);
const PIN: Rgb = (8, 8, 8);
const DATE: Rgb = (170, 170, 170);
// The tide's water under its blue line.
const WATER: Rgb = (28, 40, 72);

pub fn run(cfg: &Config) -> Result<()> {
    let mut screen = Screen::find(cfg.screen_brightness)?;
    let mut ink = Ink::new()?;
    let mut f = Frame::new(screen.width as i32 * 240 / screen.height as i32, 240);
    let live = weather::start();
    loop {
        let start = Instant::now();
        loop {
            let t = start.elapsed().as_secs_f32();
            if t >= LOGO_TIME {
                break;
            }
            draw_logo(&mut f, &mut ink, t);
            screen.show(&f)?;
            let next = Duration::from_secs_f32(((t * FPS).floor() + 1.0) / FPS);
            std::thread::sleep(next.saturating_sub(start.elapsed()));
        }

        let view = View::read(cfg);
        let pages = view.rows.len().div_ceil(PER_PAGE).max(1);
        for page in 0..pages {
            let start = Instant::now();
            while start.elapsed() < PAGE_TIME {
                // Redrawn every second for the clock; unchanged frames aren't sent.
                draw_page(&mut f, &mut ink, &view, page, pages);
                screen.show(&f)?;
                std::thread::sleep(Duration::from_secs(1));
            }
        }

        show_clock(&mut screen, &mut f, &mut ink)?;
        show_weather(&mut screen, &mut f, &mut ink, &live)?;
    }
}

// ── The logo ─────────────────────────────────────────────────────────────────

/// The logo `t` seconds in: it opens sideways from the centre (0-1.2 s), the
/// tagline types itself (from 1.5 s), the cursor blinks, then a short hold.
fn draw_logo(f: &mut Frame, ink: &mut Ink, t: f32) {
    f.clear();
    let cx = f.w / 2;
    let h = LOGO.len() as i32 / 4 / LOGO_W;
    let (x0, y0) = (cx - LOGO_W / 2, 92 - h / 2);
    let p = (t / 1.2).min(1.0);
    let half = ((LOGO_W / 2 + 6) as f32 * (1.0 - (1.0 - p).powi(3))) as i32;
    if half > 0 {
        for y in 0..h {
            for x in 0..LOGO_W {
                let sx = x0 + x;
                if sx >= cx - half && sx < cx + half {
                    let at = ((y * LOGO_W + x) * 4) as usize;
                    f.blend(sx, y0 + y, (LOGO[at], LOGO[at + 1], LOGO[at + 2]), LOGO[at + 3]);
                }
            }
        }
        if p < 1.0 {
            for y in y0 - 4..y0 + h + 4 {
                f.blend(cx - half - 1, y, FG, 217);
                f.blend(cx + half, y, FG, 217);
            }
        }
    }

    let tx = cx - ink.width(Face::Sans, TAGLINE, 17) / 2;
    if t >= 1.5 {
        let n = (((t - 1.5) / 0.08) as usize).min(TAGLINE.len());
        let shown = &TAGLINE[..n];
        ink.draw(f, Face::Sans, shown, 17, tx, 149, WHITE, Align::Left);
        let blink_on = (t / 0.45) as i32 % 2 == 0;
        if t < 7.2 && (n < TAGLINE.len() || blink_on) {
            f.rect(tx + ink.width(Face::Sans, shown, 17) + 2, 135, 8, 16, FG);
        }
    }
}

// ── The customers ────────────────────────────────────────────────────────────

/// Fine, needs a look, broken: the worst one sets a row's icon.
#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum State {
    Ok,
    Warn,
    Bad,
}

struct Row {
    state: State,
    name: String,
    files: String,
    size: String,
    backup: State,
    login: String,
    site: State,
}

/// Everything a loop of pages shows, read once before the first page.
struct View {
    /// The Pi's address, and whether it's on Wi-Fi.
    address: Option<(String, bool)>,
    rows: Vec<Row>,
    /// Bytes used and total on the backup drive.
    drive: Option<(u64, u64)>,
}

impl View {
    fn read(cfg: &Config) -> View {
        View { address: address(), rows: rows(cfg), drive: drive_use(&cfg.root()) }
    }
}

fn rows(cfg: &Config) -> Vec<Row> {
    let st = Status::read(&cfg.root().join("last-run.json"));
    let mon = Monitor::read();
    let checks_on = mon.as_ref().and_then(|m| age_minutes(&m.checked)).is_some_and(|m| m < CHECKS_STALE_MINUTES);
    let stale = st.as_ref().is_some_and(|s| age_hours(last_time(s)).is_none_or(|h| h >= STALE_HOURS));
    let latest = cfg.root().join("latest").join("customers");

    let mut names: Vec<String> = st.iter().flat_map(|s| s.customers.clone()).collect();
    for site in mon.iter().flat_map(|m| &m.sites) {
        if !names.contains(&site.customer) {
            names.push(site.customer.clone());
        }
    }

    let mut rows: Vec<Row> = names
        .into_iter()
        .map(|c| {
            let step = st.as_ref().and_then(|s| s.steps.iter().find(|x| x.name == format!("Customer {c}: photos and settings")));
            let (backup, files) = match (&st, step) {
                (None, _) => (State::Warn, "-".to_string()),
                (_, Some(x)) if x.ok => {
                    let n = x.detail.split_whitespace().next().unwrap_or("-").to_string();
                    (if stale { State::Bad } else { State::Ok }, n)
                }
                (_, Some(_)) => (State::Bad, "failed".to_string()),
                (_, None) => (State::Bad, "-".to_string()),
            };
            let size = dir_size(&latest.join(&c)).map(short_size).unwrap_or_else(|| "-".into());

            let site = mon.as_ref().and_then(|m| m.sites.iter().find(|x| x.customer == c));
            let (site, login) = match site {
                _ if !checks_on => (State::Warn, "-".to_string()),
                None => (State::Warn, "-".to_string()),
                Some(x) if x.down() && x.problem.starts_with("certificate") => {
                    (State::Bad, format!("cert {}d", x.cert_days.unwrap_or(0)))
                }
                Some(x) if x.down() => (State::Bad, "down".to_string()),
                Some(x) if x.ms == 0 => (State::Warn, "?".to_string()),
                Some(x) if !x.problem.is_empty() || x.ms > cfg.monitor_slow_ms => (State::Warn, format!("{} ms", x.ms)),
                Some(x) => (State::Ok, format!("{} ms", x.ms)),
            };
            Row { state: backup.max(site), name: c, files, size, backup, login, site }
        })
        .collect();
    rows.sort_by_key(|r| Reverse(r.state));
    rows
}

fn draw_page(f: &mut Frame, ink: &mut Ink, view: &View, page: usize, pages: usize) {
    f.clear();
    let right = f.w - 10;
    // The columns were laid out 320 px wide: a wider screen gives the extra room to the names.
    let extra = f.w - 320;

    // Top: where to SSH, and the clock (it also shows the screen is alive).
    let (icon, addr, color) = match &view.address {
        Some((ip, wifi)) => (if *wifi { I_WIFI } else { I_CABLE }, ip.as_str(), FG),
        None => (I_CABLE, "no network", WARN),
    };
    ink.draw(f, Face::Icons, &icon.to_string(), 15, 10, 21, DIM, Align::Left);
    ink.draw(f, Face::Sans, addr, 14, 31, 20, color, Align::Left);
    ink.draw(f, Face::Sans, &Local::now().format("%a %H:%M").to_string(), 14, right, 20, FG, Align::Right);
    f.rect(10, 31, f.w - 20, 1, LINE);

    // Column labels.
    let title = if pages > 1 { format!("customers {}/{pages}", page + 1) } else { "customers".to_string() };
    ink.draw(f, Face::Sans, &title, 11, 10, 48, DIM, Align::Left);
    for (icon, label, x) in [(I_FILES, "files", 152 + extra), (I_SIZE, "size", 226 + extra), (I_LOGIN, "login", right)] {
        let lw = ink.width(Face::Sans, label, 11);
        ink.draw(f, Face::Sans, label, 11, x, 48, DIM, Align::Right);
        ink.draw(f, Face::Icons, &icon.to_string(), 11, x - lw - 4, 49, DIM, Align::Right);
    }

    // One row per customer.
    let shown = view.rows.iter().skip(page * PER_PAGE).take(PER_PAGE);
    for (i, r) in shown.enumerate() {
        let y = 74 + i as i32 * 27;
        let (icon, color) = match r.state {
            State::Ok => (I_OK, OK),
            State::Warn => (I_WARN, WARN),
            State::Bad => (I_BAD, BAD),
        };
        ink.draw(f, Face::Icons, &icon.to_string(), 16, 10, y + 1, color, Align::Left);
        let name = ink.clip(Face::Sans, &r.name, 16, 76 + extra);
        ink.draw(f, Face::Sans, &name, 16, 34, y, FG, Align::Left);
        let backup = match r.backup {
            State::Ok => FG,
            State::Warn => DIM,
            State::Bad => BAD,
        };
        ink.draw(f, Face::Sans, &r.files, 14, 152 + extra, y, backup, Align::Right);
        ink.draw(f, Face::Sans, &r.size, 14, 226 + extra, y, backup, Align::Right);
        let (face, login) = match r.site {
            State::Ok => (Face::Sans, FG),
            State::Warn => (Face::Sans, WARN),
            State::Bad => (Face::Bold, BAD),
        };
        ink.draw(f, face, &r.login, 14, right, y, login, Align::Right);
    }
    if view.rows.is_empty() {
        ink.draw(f, Face::Sans, "No customers yet", 14, 34, 74, DIM, Align::Left);
    }

    // Bottom: how much of the backup drive the backups use.
    f.rect(10, 205, f.w - 20, 1, LINE);
    ink.draw(f, Face::Icons, &I_DRIVE.to_string(), 20, 10, 232, DIM, Align::Left);
    let (label, used, total) = match view.drive {
        Some((used, total)) => (format!("{} of {}", short_size(used), short_size(total)), used, total),
        None => ("no drive".to_string(), 0, 1),
    };
    let lw = ink.width(Face::Sans, &label, 16);
    ink.draw(f, Face::Sans, &label, 16, right, 229, DIM, Align::Right);
    let (bx, bw) = (38, right - lw - 10 - 38);
    f.round_rect(bx, 218, bw, 10, TRACK);
    let fill = (bw as f64 * used as f64 / total.max(1) as f64) as i32;
    f.round_rect(bx, 218, fill.clamp(10, bw), 10, BAR);
}

// ── The flip clock ───────────────────────────────────────────────────────────

/// Hours on the left card, minutes on the right, the date under them.
const CARD_W: i32 = 138;
const CARD_H: i32 = 132;
const CARD_Y: i32 = 36;
const CARD_GAP: i32 = 16;
const CARD_RADIUS: f32 = 9.0;
const DIGITS_PX: u32 = 104;

/// One card shows `from` until `at` seconds into the clock, then falls over to `to`.
struct Flip {
    from: String,
    to: String,
    at: f32,
}

/// The clock, like the old flip clock radios: when it comes up the cards flip
/// from blank to the time one after the other, and they flip again when the time changes.
fn show_clock(screen: &mut Screen, f: &mut Frame, ink: &mut Ink) -> Result<()> {
    let mut cards = Cards::new();
    let now = Local::now();
    let mut flips = [
        Flip { from: String::new(), to: now.format("%H").to_string(), at: 0.3 },
        Flip { from: String::new(), to: now.format("%M").to_string(), at: 0.55 },
    ];
    let start = Instant::now();
    loop {
        let t = start.elapsed().as_secs_f32();
        if t >= CLOCK_TIME {
            return Ok(());
        }
        let now = Local::now();
        for (flip, part) in flips.iter_mut().zip([now.format("%H").to_string(), now.format("%M").to_string()]) {
            if part != flip.to && t >= flip.at + FLIP_TIME {
                *flip = Flip { from: std::mem::take(&mut flip.to), to: part, at: t };
            }
        }

        f.clear();
        let x0 = (f.w - 2 * CARD_W - CARD_GAP) / 2;
        for (i, flip) in flips.iter().enumerate() {
            cards.draw(f, ink, flip, t, x0 + i as i32 * (CARD_W + CARD_GAP));
        }
        let date = now.format("%A %-d %B").to_string();
        ink.draw(f, Face::Sans, &date, 22, (f.w - ink.width(Face::Sans, &date, 22)) / 2, 208, DATE, Align::Left);
        screen.show(f)?;

        // Smooth while a card falls, otherwise just often enough to catch the next minute.
        let moving = flips.iter().any(|x| t < x.at + FLIP_TIME);
        let next = if moving { ((t * FPS).floor() + 1.0) / FPS } else { t + 0.25 };
        std::thread::sleep(Duration::from_secs_f32(next).saturating_sub(start.elapsed()));
    }
}

/// Each card face drawn once, by the digits on it, and the card's rounded outline.
struct Cards {
    faces: HashMap<String, Frame>,
    mask: Vec<u8>,
}

impl Cards {
    fn new() -> Cards {
        let r = CARD_RADIUS;
        let mut mask = Vec::with_capacity((CARD_W * CARD_H) as usize);
        for y in 0..CARD_H {
            for x in 0..CARD_W {
                let (px, py) = (x as f32 + 0.5, y as f32 + 0.5);
                let dx = px - px.clamp(r, CARD_W as f32 - r);
                let dy = py - py.clamp(r, CARD_H as f32 - r);
                mask.push(((r + 0.5 - (dx * dx + dy * dy).sqrt()).clamp(0.0, 1.0) * 255.0) as u8);
            }
        }
        Cards { faces: HashMap::new(), mask }
    }

    /// A card showing `text`: the top half a touch lighter, a split across the middle,
    /// and the pins it turns on at both ends of the split.
    fn face(&mut self, ink: &mut Ink, text: &str) {
        self.faces.entry(text.to_string()).or_insert_with(|| {
            let mut c = Frame::new(CARD_W, CARD_H);
            let half = CARD_H / 2;
            c.rect(0, 0, CARD_W, half, CARD_TOP);
            c.rect(0, half, CARD_W, CARD_H - half, CARD_BOTTOM);
            let m = ink.font(Face::Bold).metrics('0', DIGITS_PX as f32);
            let base = (CARD_H + m.height as i32) / 2 + m.ymin;
            let w = ink.width(Face::Bold, text, DIGITS_PX);
            ink.draw(&mut c, Face::Bold, text, DIGITS_PX, (CARD_W - w) / 2, base, WHITE, Align::Left);
            c.rect(0, half - 2, CARD_W, 5, BG);
            c.rect(0, half - 8, 5, 17, PIN);
            c.rect(CARD_W - 5, half - 8, 5, 17, PIN);
            c
        });
    }

    /// One card `t` seconds into the clock. While it flips, the new top half is already
    /// there behind the old one, which falls towards you (darker, wider at its free edge,
    /// faster as it goes), then the new bottom half comes down over the old one.
    fn draw(&mut self, f: &mut Frame, ink: &mut Ink, flip: &Flip, t: f32, x: i32) {
        self.face(ink, &flip.from);
        self.face(ink, &flip.to);
        let (old, new) = (&self.faces[&flip.from], &self.faces[&flip.to]);
        let half = CARD_H / 2;
        let p = ((t - flip.at) / FLIP_TIME).clamp(0.0, 1.0);
        if p <= 0.0 || p >= 1.0 {
            self.put(f, if p <= 0.0 { old } else { new }, x, 0..CARD_H);
            return;
        }
        self.put(f, new, x, 0..half);
        self.put(f, old, x, half..CARD_H);

        let angle = std::f32::consts::PI * p * p;
        let (top, card) = if angle < std::f32::consts::FRAC_PI_2 { (true, old) } else { (false, new) };
        let h = (half as f32 * angle.cos().abs()).round() as i32;
        let light = 1.0 - 0.55 * angle.sin();
        let cx = CARD_W as f32 / 2.0;
        for dy in 0..h {
            // How far this row is from the hinge, 0 to 1, and which row of the face it shows.
            let (far, sy, y) = if top {
                ((h - dy) as f32 / h as f32, dy * half / h, CARD_Y + half - h + dy)
            } else {
                ((dy + 1) as f32 / h as f32, half + dy * half / h, CARD_Y + half + dy)
            };
            let wide = 1.0 + 0.12 * angle.sin() * far;
            let reach = (cx * wide).ceil() as i32;
            for ox in -reach..reach {
                let sx = (cx + (ox as f32 + 0.5) / wide) as i32;
                if !(0..CARD_W).contains(&sx) {
                    continue;
                }
                let at = (sy * CARD_W + sx) as usize;
                let (r, g, b) = card.px[at];
                let shade = |v: u8| (v as f32 * light) as u8;
                f.blend(x + cx as i32 + ox, y, (shade(r), shade(g), shade(b)), self.mask[at]);
            }
        }
    }

    /// Rows `rows` of a card face, in place.
    fn put(&self, f: &mut Frame, card: &Frame, x: i32, rows: Range<i32>) {
        for y in rows {
            for cx in 0..CARD_W {
                let at = (y * CARD_W + cx) as usize;
                f.blend(x + cx, CARD_Y + y, card.px[at], self.mask[at]);
            }
        }
    }
}

// ── Facts ────────────────────────────────────────────────────────────────────

/// The Pi's address on the way to the internet, and whether that's Wi-Fi.
fn address() -> Option<(String, bool)> {
    let out = Command::new("ip").args(["-4", "-o", "route", "get", "1.1.1.1"]).output().ok()?;
    let text = String::from_utf8_lossy(&out.stdout);
    let after = |key: &str| text.split_whitespace().skip_while(|w| *w != key).nth(1).map(str::to_string);
    let (dev, src) = (after("dev")?, after("src")?);
    Some((src, Path::new("/sys/class/net").join(dev).join("wireless").exists()))
}

/// Bytes used and total on the drive holding `root`.
fn drive_use(root: &Path) -> Option<(u64, u64)> {
    let out = Command::new("df").args(["-P", "-B1"]).arg(root).output().ok()?;
    let text = String::from_utf8_lossy(&out.stdout);
    let cols: Vec<&str> = text.lines().nth(1)?.split_whitespace().collect();
    let (used, free): (u64, u64) = (cols.get(2)?.parse().ok()?, cols.get(3)?.parse().ok()?);
    Some((used, used + free))
}

/// Everything under `dir`, in bytes.
fn dir_size(dir: &Path) -> Option<u64> {
    let mut total = 0;
    for entry in std::fs::read_dir(dir).ok()?.flatten() {
        let Ok(meta) = entry.metadata() else { continue };
        total += if meta.is_dir() { dir_size(&entry.path()).unwrap_or(0) } else { meta.len() };
    }
    Some(total)
}

/// 464 KB, 1.4 MB, 51 MB, 1.8 TB: few digits, to fit a column.
fn short_size(bytes: u64) -> String {
    let b = bytes as f64;
    for (unit, size) in [("TB", 1u64 << 40), ("GB", 1 << 30), ("MB", 1 << 20)] {
        let v = b / size as f64;
        if v >= 1.0 {
            return if v >= 10.0 { format!("{v:.0} {unit}") } else { format!("{v:.1} {unit}") };
        }
    }
    format!("{} KB", (b / 1024.0).round())
}

fn age_minutes(ts: &str) -> Option<i64> {
    let t = chrono::NaiveDateTime::parse_from_str(ts, "%Y-%m-%d %H:%M:%S").ok()?;
    Some((Local::now().naive_local() - t).num_minutes())
}

/// When the last backup ended (or started, if it never finished).
fn last_time(s: &Status) -> &str {
    if s.finished.is_empty() {
        &s.started
    } else {
        &s.finished
    }
}

// ── Tide and wind ────────────────────────────────────────────────────────────

/// Draws one weather page; false (nothing drawn) when its data isn't there.
type Page = fn(&mut Frame, &mut Ink, &Live, DateTime<Utc>) -> bool;

/// The tide page, then the wind page, each only when its data is there.
fn show_weather(screen: &mut Screen, f: &mut Frame, ink: &mut Ink, live: &Arc<Mutex<Live>>) -> Result<()> {
    let pages: [Page; 2] = [draw_tide, draw_wind];
    for draw in pages {
        let start = Instant::now();
        while start.elapsed() < WEATHER_TIME {
            // Redrawn every second for the clock in the corner.
            let now_live = live.lock().map(|l| l.clone()).unwrap_or_default();
            if !draw(f, ink, &now_live, Utc::now()) {
                break;
            }
            screen.show(f)?;
            std::thread::sleep(Duration::from_secs(1));
        }
    }
    Ok(())
}

/// Top bar of the tide and wind pages: title in color, the place, the time on the right.
fn weather_header(f: &mut Frame, ink: &mut Ink, title: &str, place: &str, color: Rgb) {
    f.clear();
    ink.draw(f, Face::Bold, title, 15, 10, 21, color, Align::Left);
    let x = 10 + ink.width(Face::Bold, title, 15) + 7;
    ink.draw(f, Face::Sans, place, 13, x, 21, DIM, Align::Left);
    ink.draw(f, Face::Sans, &Local::now().format("%a %H:%M").to_string(), 14, f.w - 10, 20, FG, Align::Right);
    f.rect(10, 31, f.w - 20, 1, LINE);
}

fn local_hhmm(t: DateTime<Utc>) -> String {
    t.with_timezone(&Local).format("%H:%M").to_string()
}

/// The tide: the water from 4 hours ago to 20 hours ahead, each high and low with its
/// time, a dotted line for now, then the level now and the next high and low.
/// False (nothing drawn) when the tides aren't downloaded yet.
fn draw_tide(f: &mut Frame, ink: &mut Ink, live: &Live, now: DateTime<Utc>) -> bool {
    let tides = &live.tides;
    let (Some(h_now), Some(h_soon)) = (weather::height_at(tides, now), weather::height_at(tides, now + Span::minutes(10)))
    else {
        return false;
    };
    weather_header(f, ink, "TIDE", "Rimouski", BAR);

    let (gx0, gx1, gy0, gy1) = (10.0, (f.w - 10) as f32, 56.0, 150.0);
    let (t0, t1) = (now - Span::hours(4), now + Span::hours(20));
    let span = (t1 - t0).num_seconds() as f32;
    let lo = tides.iter().map(|t| t.height).fold(f32::MAX, f32::min);
    let hi = tides.iter().map(|t| t.height).fold(f32::MIN, f32::max).max(lo + 0.1);
    let x_of = |t: DateTime<Utc>| gx0 + (t - t0).num_seconds() as f32 * (gx1 - gx0) / span;
    let y_of = |h: f32| gy1 - (h - lo) / (hi - lo) * (gy1 - gy0);
    let t_of = |x: f32| t0 + Span::seconds(((x - gx0) / (gx1 - gx0) * span) as i64);

    // The water, then its line on top.
    let mut line = Vec::new();
    for x in gx0 as i32..=gx1 as i32 {
        let Some(h) = weather::height_at(tides, t_of(x as f32 + 0.5)) else { continue };
        let y = y_of(h);
        f.rect(x, y.ceil() as i32, 1, gy1 as i32 - y.ceil() as i32, WATER);
        f.blend(x, y.floor() as i32, WATER, ((y.ceil() - y) * 255.0) as u8);
        line.push((x as f32 + 0.5, y));
    }
    for w in line.windows(2) {
        f.line(w[0], w[1], 2.0, BAR);
    }

    // Hour marks every 6 hours.
    let mut t = t0 - Span::seconds(t0.timestamp() % 3600) + Span::hours(1);
    while t < t1 {
        let hour: u32 = t.with_timezone(&Local).format("%H").to_string().parse().unwrap_or(1);
        if hour.is_multiple_of(6) {
            let x = x_of(t) as i32;
            f.rect(x, gy1 as i32 + 1, 1, 4, DIM);
            let label = format!("{hour:02}h");
            ink.draw(f, Face::Sans, &label, 10, x - ink.width(Face::Sans, &label, 10) / 2, gy1 as i32 + 17, DIM, Align::Left);
        }
        t += Span::hours(1);
    }

    // Each high and low with its time.
    for tide in tides.iter().filter(|t| t.when >= t0 && t.when <= t1) {
        let label = local_hhmm(tide.when);
        let w = ink.width(Face::Sans, &label, 10);
        let x = (x_of(tide.when) as i32 - w / 2).clamp(gx0 as i32, gx1 as i32 - w);
        ink.draw(f, Face::Sans, &label, 10, x, y_of(tide.height) as i32 - 6, WHITE, Align::Left);
    }

    // Now: a dotted line and a dot on the water.
    let xn = x_of(now);
    for y in (gy0 as i32 - 10..gy1 as i32).step_by(4) {
        f.rect(xn as i32, y, 1, 2, WHITE);
    }
    f.disc(xn as i32 as f32 + 0.5, y_of(h_now), 4.0, WHITE);

    // Under the graph: the level now and which way it goes, then the next high and low.
    ink.draw(f, Face::Sans, "Now", 13, 10, 194, DIM, Align::Left);
    let level = format!("{h_now:.1} m");
    ink.draw(f, Face::Bold, &level, 17, 46, 194, BAR, Align::Left);
    let xa = (46 + ink.width(Face::Bold, &level, 17) + 9) as f32;
    let rising = h_soon > h_now;
    let arrow = if rising { [(xa, 193.0), (xa + 11.0, 193.0), (xa + 5.5, 182.0)] } else { [(xa, 182.0), (xa + 11.0, 182.0), (xa + 5.5, 193.0)] };
    f.triangle(arrow, BAR);
    ink.draw(f, Face::Sans, if rising { "rising" } else { "falling" }, 13, xa as i32 + 17, 194, DIM, Align::Left);
    if let Some(t) = weather::next(tides, now, true) {
        ink.draw(f, Face::Sans, "High", 12, 10, 224, DIM, Align::Left);
        ink.draw(f, Face::Bold, &format!("{}   {:.1} m", local_hhmm(t.when), t.height), 12, 42, 224, WHITE, Align::Left);
    }
    if let Some(t) = weather::next(tides, now, false) {
        let text = format!("{}   {:.1} m", local_hhmm(t.when), t.height);
        ink.draw(f, Face::Bold, &text, 12, f.w - 10, 224, WHITE, Align::Right);
        let x = f.w - 10 - ink.width(Face::Bold, &text, 12) - 6;
        ink.draw(f, Face::Sans, "Low", 12, x, 224, DIM, Align::Right);
    }
    true
}

/// The wind: a compass with an arrow blowing the way the wind goes, the speed in knots,
/// the gusts, then the "feels like" temperature and the real one.
/// False (nothing drawn) without a reading from the last 3 hours.
fn draw_wind(f: &mut Frame, ink: &mut Ink, live: &Live, now: DateTime<Utc>) -> bool {
    let Some(w) = live.wind.as_ref().filter(|w| now - w.measured < Span::hours(3) && (w.kmh.is_some() || w.feels.is_some()))
    else {
        return false;
    };
    weather_header(f, ink, "WIND", "Pointe-au-Père", OK);

    // The compass.
    let (cx, cy, r) = (80.0_f32, 132.0_f32, 62.0_f32);
    f.ring(cx, cy, r, 2.0, LINE);
    let at = |deg: f32, dist: f32| (cx + deg.to_radians().sin() * dist, cy - deg.to_radians().cos() * dist);
    for a in (0..360).step_by(45) {
        f.line(at(a as f32, r - 7.0), at(a as f32, r), 1.5, DIM);
    }
    for (i, letter) in ["N", "E", "S", "W"].iter().enumerate() {
        let (x, y) = at(i as f32 * 90.0, r - 18.0);
        let x = x as i32 - ink.width(Face::Bold, letter, 12) / 2;
        ink.draw(f, Face::Bold, letter, 12, x, y as i32 + 5, if i == 0 { WHITE } else { DIM }, Align::Left);
    }
    // The arrow: its tail on the side the wind comes from, its head where it blows to.
    if let Some(d) = w.dir {
        let d = d as f32;
        let tail = at(d, r - 26.0);
        let tip = at(d + 180.0, r - 24.0);
        let base = at(d + 180.0, r - 44.0);
        let (s, c) = (d.to_radians().sin(), d.to_radians().cos());
        f.line(tail, base, 5.0, OK);
        f.triangle([(base.0 + c * 11.0, base.1 + s * 11.0), (base.0 - c * 11.0, base.1 - s * 11.0), tip], OK);
        f.disc(tail.0, tail.1, 4.5, OK);
    }

    // The wind in numbers.
    let xr = 168;
    if let Some(kmh) = w.kmh {
        let speed = weather::knots(kmh).to_string();
        ink.draw(f, Face::Bold, &speed, 50, xr, 96, OK, Align::Left);
        ink.draw(f, Face::Bold, "kn", 17, xr + ink.width(Face::Bold, &speed, 50) + 6, 96, OK, Align::Left);
        if let Some(gust) = w.gust_kmh {
            ink.draw(f, Face::Sans, &format!("gust {} kn", weather::knots(gust)), 14, xr, 119, WHITE, Align::Left);
        }
        if let Some(d) = w.dir {
            ink.draw(f, Face::Sans, &format!("from {} {d}°", weather::compass(d)), 14, xr, 139, DIM, Align::Left);
        }
    }

    // The temperature: the "ressenti" big, the real air temperature small.
    if let (Some(feels), Some(temp)) = (w.feels, w.temp) {
        ink.draw(f, Face::Sans, "feels like", 12, xr, 166, DIM, Align::Left);
        let big = (feels.round() as i32).to_string();
        ink.draw(f, Face::Bold, &big, 36, xr, 204, WHITE, Align::Left);
        ink.draw(f, Face::Bold, "°C", 17, xr + ink.width(Face::Bold, &big, 36) + 4, 186, WHITE, Align::Left);
        ink.draw(f, Face::Sans, &format!("air {temp:.1}°C"), 12, xr, 226, DIM, Align::Left);
    }

    // How fresh it is.
    let minutes = (now - w.measured).num_minutes().max(0);
    ink.draw(f, Face::Sans, &format!("measured {minutes} min ago"), 10, 10, 230, if minutes > 30 { BAD } else { DIM }, Align::Left);
    true
}

// ── Letters and icons ────────────────────────────────────────────────────────

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
enum Face {
    Sans,
    Bold,
    Icons,
}

enum Align {
    Left,
    Right,
}

/// The fonts, and every letter already drawn once (the Pi is slow to redraw them).
struct Ink {
    sans: Font,
    bold: Font,
    icons: Font,
    cache: HashMap<(Face, char, u32), (Metrics, Vec<u8>)>,
}

impl Ink {
    fn new() -> Result<Ink> {
        let load = |bytes| Font::from_bytes(bytes, FontSettings::default()).map_err(anyhow::Error::msg);
        Ok(Ink { sans: load(SANS)?, bold: load(BOLD)?, icons: load(ICONS)?, cache: HashMap::new() })
    }

    fn font(&self, face: Face) -> &Font {
        match face {
            Face::Sans => &self.sans,
            Face::Bold => &self.bold,
            Face::Icons => &self.icons,
        }
    }

    fn width(&self, face: Face, s: &str, px: u32) -> i32 {
        let font = self.font(face);
        let mut w = 0.0;
        let mut prev = None;
        for c in s.chars() {
            if let Some(p) = prev {
                w += font.horizontal_kern(p, c, px as f32).unwrap_or(0.0);
            }
            w += font.metrics(c, px as f32).advance_width;
            prev = Some(c);
        }
        w.round() as i32
    }

    /// `s` cut with "…" to fit `max` pixels.
    fn clip(&self, face: Face, s: &str, px: u32, max: i32) -> String {
        if self.width(face, s, px) <= max {
            return s.to_string();
        }
        let mut cut: String = s.to_string();
        while !cut.is_empty() && self.width(face, &format!("{cut}…"), px) > max {
            cut.pop();
        }
        format!("{cut}…")
    }

    /// Writes `s` with its baseline at `y`, starting (Left) or ending (Right) at `x`.
    #[allow(clippy::too_many_arguments)]
    fn draw(&mut self, f: &mut Frame, face: Face, s: &str, px: u32, x: i32, y: i32, color: Rgb, align: Align) {
        let start = match align {
            Align::Left => x,
            Align::Right => x - self.width(face, s, px),
        };
        let Ink { sans, bold, icons, cache } = self;
        let font = match face {
            Face::Sans => &*sans,
            Face::Bold => &*bold,
            Face::Icons => &*icons,
        };
        let mut pen = start as f32;
        let mut prev = None;
        for c in s.chars() {
            if let Some(p) = prev {
                pen += font.horizontal_kern(p, c, px as f32).unwrap_or(0.0);
            }
            let (m, bitmap) = cache.entry((face, c, px)).or_insert_with(|| font.rasterize(c, px as f32));
            let gx = pen.round() as i32 + m.xmin;
            let gy = y - m.height as i32 - m.ymin;
            for (i, &a) in bitmap.iter().enumerate() {
                if a > 0 {
                    f.blend(gx + (i % m.width) as i32, gy + (i / m.width) as i32, color, a);
                }
            }
            pen += m.advance_width;
            prev = Some(c);
        }
    }
}

// ── Pixels ───────────────────────────────────────────────────────────────────

/// One full picture for the screen, drawn in memory then sent in one go.
struct Frame {
    w: i32,
    h: i32,
    px: Vec<Rgb>,
}

impl Frame {
    fn new(w: i32, h: i32) -> Frame {
        Frame { w, h, px: vec![BG; (w * h) as usize] }
    }

    fn clear(&mut self) {
        self.px.fill(BG);
    }

    /// Mixes `color` into the pixel at x,y; `alpha` 255 covers it fully.
    fn blend(&mut self, x: i32, y: i32, color: Rgb, alpha: u8) {
        if x < 0 || y < 0 || x >= self.w || y >= self.h {
            return;
        }
        let p = &mut self.px[(y * self.w + x) as usize];
        let mix = |under: u8, over: u8| ((under as u32 * (255 - alpha as u32) + over as u32 * alpha as u32) / 255) as u8;
        *p = (mix(p.0, color.0), mix(p.1, color.1), mix(p.2, color.2));
    }

    fn rect(&mut self, x: i32, y: i32, w: i32, h: i32, color: Rgb) {
        for yy in y..y + h {
            for xx in x..x + w {
                self.blend(xx, yy, color, 255);
            }
        }
    }

    /// Paints a shape with smooth edges: `dist` is how far a point is from its edge
    /// (negative inside), checked for every pixel in the box x0,y0 to x1,y1.
    fn shape(&mut self, (x0, y0, x1, y1): (f32, f32, f32, f32), color: Rgb, dist: impl Fn(f32, f32) -> f32) {
        for y in y0.floor() as i32 - 1..=y1.ceil() as i32 + 1 {
            for x in x0.floor() as i32 - 1..=x1.ceil() as i32 + 1 {
                let a = (0.5 - dist(x as f32 + 0.5, y as f32 + 0.5)).clamp(0.0, 1.0);
                if a > 0.0 {
                    self.blend(x, y, color, (a * 255.0).round() as u8);
                }
            }
        }
    }

    fn disc(&mut self, cx: f32, cy: f32, r: f32, color: Rgb) {
        self.shape((cx - r, cy - r, cx + r, cy + r), color, |x, y| (x - cx).hypot(y - cy) - r);
    }

    /// A circle outline `w` thick.
    fn ring(&mut self, cx: f32, cy: f32, r: f32, w: f32, color: Rgb) {
        let o = r + w;
        self.shape((cx - o, cy - o, cx + o, cy + o), color, |x, y| ((x - cx).hypot(y - cy) - r).abs() - w / 2.0);
    }

    /// A line `w` thick with round ends.
    fn line(&mut self, a: (f32, f32), b: (f32, f32), w: f32, color: Rgb) {
        let (dx, dy) = (b.0 - a.0, b.1 - a.1);
        let len2 = (dx * dx + dy * dy).max(1e-6);
        let bounds = (a.0.min(b.0) - w, a.1.min(b.1) - w, a.0.max(b.0) + w, a.1.max(b.1) + w);
        self.shape(bounds, color, |x, y| {
            let t = (((x - a.0) * dx + (y - a.1) * dy) / len2).clamp(0.0, 1.0);
            (x - a.0 - t * dx).hypot(y - a.1 - t * dy) - w / 2.0
        });
    }

    fn triangle(&mut self, p: [(f32, f32); 3], color: Rgb) {
        // Which way round the corners go, so every edge's outside is on the same side.
        let turn = ((p[1].0 - p[0].0) * (p[2].1 - p[0].1) - (p[1].1 - p[0].1) * (p[2].0 - p[0].0)).signum();
        let edges: Vec<_> = (0..3)
            .map(|i| {
                let (a, b) = (p[i], p[(i + 1) % 3]);
                let len = (b.0 - a.0).hypot(b.1 - a.1).max(1e-6);
                (a, (b.1 - a.1) * turn / len, -(b.0 - a.0) * turn / len)
            })
            .collect();
        let xs = p.map(|q| q.0);
        let ys = p.map(|q| q.1);
        let bounds = (xs.iter().copied().fold(f32::MAX, f32::min), ys.iter().copied().fold(f32::MAX, f32::min),
                      xs.iter().copied().fold(f32::MIN, f32::max), ys.iter().copied().fold(f32::MIN, f32::max));
        self.shape(bounds, color, |x, y| edges.iter().map(|(a, nx, ny)| (x - a.0) * nx + (y - a.1) * ny).fold(f32::MIN, f32::max));
    }

    /// The colour at pixel x,y of a `w` by `h` screen showing this frame stretched to fill it,
    /// blended from the 4 nearest pixels so the letters stay smooth.
    fn sample(&self, x: usize, y: usize, w: usize, h: usize) -> Rgb {
        if (w, h) == (self.w as usize, self.h as usize) {
            return self.px[y * w + x];
        }
        let fx = ((x as f32 + 0.5) * self.w as f32 / w as f32 - 0.5).clamp(0.0, (self.w - 1) as f32);
        let fy = ((y as f32 + 0.5) * self.h as f32 / h as f32 - 0.5).clamp(0.0, (self.h - 1) as f32);
        let (x0, y0) = (fx as usize, fy as usize);
        let (x1, y1) = ((x0 + 1).min(self.w as usize - 1), (y0 + 1).min(self.h as usize - 1));
        let (tx, ty) = (fx - x0 as f32, fy - y0 as f32);
        let at = |x: usize, y: usize| self.px[y * self.w as usize + x];
        let (a, b, c, d) = (at(x0, y0), at(x1, y0), at(x0, y1), at(x1, y1));
        let mix = |a: u8, b: u8, c: u8, d: u8| {
            let top = a as f32 + (b as f32 - a as f32) * tx;
            let bottom = c as f32 + (d as f32 - c as f32) * tx;
            (top + (bottom - top) * ty).round() as u8
        };
        (mix(a.0, b.0, c.0, d.0), mix(a.1, b.1, c.1, d.1), mix(a.2, b.2, c.2, d.2))
    }

    /// A bar with fully round ends, edges smoothed.
    fn round_rect(&mut self, x: i32, y: i32, w: i32, h: i32, color: Rgb) {
        let r = h as f32 / 2.0;
        let (left, right) = (x as f32 + r, (x + w) as f32 - r);
        let mid = y as f32 + r;
        for yy in y..y + h {
            for xx in x..x + w {
                let (px, py) = (xx as f32 + 0.5, yy as f32 + 0.5);
                let dx = (left - px).max(px - right).max(0.0);
                let d = (dx * dx + (py - mid).powi(2)).sqrt();
                let a = (r + 0.5 - d).clamp(0.0, 1.0);
                self.blend(xx, yy, color, (a * 255.0) as u8);
            }
        }
    }
}

/// The small screen's framebuffer. Small SPI screens use the fbtft drivers,
/// which name their framebuffer "fb_<chip>" (ours: fb_ili9486; the old 3.2" was fb_ili9340).
struct Screen {
    dev: File,
    width: u32,
    height: u32,
    stride: usize,
    /// What the screen shows now, so only the rows that change are sent.
    shown: Vec<u8>,
    /// 100 = the colors as drawn; lower dims them all.
    brightness: u32,
}

impl Screen {
    fn find(brightness: u8) -> Result<Screen> {
        for entry in std::fs::read_dir("/sys/class/graphics").context("no framebuffers")?.flatten() {
            let sys = entry.path();
            let name = read_sys(&sys, "name");
            if !name.starts_with("fb_") {
                continue;
            }
            if read_sys(&sys, "bits_per_pixel") != "16" {
                bail!("{name}: only 16-bit screens are supported");
            }
            let size = read_sys(&sys, "virtual_size");
            let (w, h) = size.split_once(',').context("bad screen size")?;
            let dev = PathBuf::from("/dev").join(entry.file_name());
            return Ok(Screen {
                dev: std::fs::OpenOptions::new()
                    .write(true)
                    .open(&dev)
                    .with_context(|| format!("cannot open {}", dev.display()))?,
                width: w.parse()?,
                height: h.parse()?,
                stride: read_sys(&sys, "stride").parse()?,
                shown: Vec::new(),
                brightness: brightness.min(100) as u32,
            });
        }
        bail!("no small screen found (run pi/screen.sh on the Pi, then restart)")
    }

    fn show(&mut self, f: &Frame) -> Result<()> {
        let (w, h) = (self.width as usize, self.height as usize);
        let mut bytes = vec![0u8; self.stride * h];
        for y in 0..h {
            for x in 0..w {
                let (r, g, b) = f.sample(x, y, w, h);
                let dim = |v: u8| (v as u32 * self.brightness / 100) as u16;
                let (r, g, b) = (dim(r), dim(g), dim(b));
                // Green gets one more bit than red and blue: a grey keeps it in step, or dark greys turn green.
                let g6 = if r == g && g == b { (r >> 3) << 1 } else { g >> 2 };
                let p = ((r >> 3) << 11) | (g6 << 5) | (b >> 3);
                let at = y * self.stride + x * 2;
                bytes[at..at + 2].copy_from_slice(&p.to_le_bytes());
            }
        }
        // The screen is slow to fill, so only the band of rows that changed is sent.
        let line = self.stride;
        let changed = |y: &usize| self.shown.get(y * line..(y + 1) * line) != Some(&bytes[y * line..(y + 1) * line]);
        let Some(first) = (0..h).find(changed) else { return Ok(()) };
        let last = (0..h).rev().find(changed).unwrap_or(first);
        self.dev.seek(SeekFrom::Start((first * line) as u64))?;
        self.dev.write_all(&bytes[first * line..(last + 1) * line])?;
        self.shown = bytes;
        Ok(())
    }
}

fn read_sys(dir: &Path, file: &str) -> String {
    std::fs::read_to_string(dir.join(file)).unwrap_or_default().trim().to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Draws the tide and wind pages from the live data, as the 480x320 screen shows them,
    /// into $SHOTS (PPM pictures). Needs the internet: `SHOTS=/tmp cargo test shots -- --ignored`.
    #[test]
    #[ignore]
    fn shots() {
        let dir = std::env::var("SHOTS").expect("set SHOTS to a folder");
        let live = Live { tides: weather::fetch_tides().expect("tides"), wind: weather::fetch_wind() };
        let mut ink = Ink::new().unwrap();
        let mut f = Frame::new(360, 240);
        let pages: [(&str, Page); 2] = [("tide", draw_tide), ("wind", draw_wind)];
        for (name, draw) in pages {
            assert!(draw(&mut f, &mut ink, &live, Utc::now()), "{name}: no data");
            let mut ppm = b"P6\n480 320\n255\n".to_vec();
            for y in 0..320 {
                for x in 0..480 {
                    let (r, g, b) = f.sample(x, y, 480, 320);
                    ppm.extend([r, g, b]);
                }
            }
            std::fs::write(format!("{dir}/{name}.ppm"), ppm).unwrap();
        }
    }
}

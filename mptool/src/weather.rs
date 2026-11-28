//! Tides for Rimouski and the wind at Pointe-au-Père, for the little screen.
//! Same sources as the miniesp32 clock: the Canadian Hydrographic Service (station 02985,
//! same as marees.gc.ca) and Environment Canada's live station at Pointe-au-Père (7056068).
//! A thread downloads them in the background, so the screen never waits on the internet.
//! No internet: the lists stay empty and the screen just skips the tide and wind pages.

use chrono::{DateTime, Duration, Utc};
use serde_json::Value;
use std::process::Command;
use std::sync::{Arc, Mutex};

const TIDE_STATION: &str = "5cebf1e03d0f4a073c4bbd92";
const WIND_STATION: &str = "7056068";
/// Tide predictions don't change: every 6 hours is plenty. The wind every 5 minutes.
const TIDE_EVERY: i64 = 6 * 3600;
const WIND_EVERY: i64 = 5 * 60;
/// A download failed: try again in a minute.
const RETRY: i64 = 60;

/// A high or low tide.
#[derive(Clone)]
pub struct Tide {
    pub when: DateTime<Utc>,
    /// Meters.
    pub height: f32,
    pub high: bool,
}

#[derive(Clone)]
pub struct Wind {
    /// 10 minute average, km/h.
    pub kmh: Option<f32>,
    /// Strongest gust in the last 10 minutes, km/h.
    pub gust_kmh: Option<f32>,
    /// Where the wind comes FROM, degrees (0 = north, 90 = east).
    pub dir: Option<i32>,
    /// The real air temperature, °C.
    pub temp: Option<f32>,
    /// The "ressenti": wind chill in winter, humidex in summer.
    pub feels: Option<f32>,
    /// When the station measured it.
    pub measured: DateTime<Utc>,
}

#[derive(Clone, Default)]
pub struct Live {
    pub tides: Vec<Tide>,
    pub wind: Option<Wind>,
}

/// Starts the downloads in the background; the screen reads the latest from the lock.
pub fn start() -> Arc<Mutex<Live>> {
    let live = Arc::new(Mutex::new(Live::default()));
    let shared = live.clone();
    std::thread::spawn(move || {
        let (mut next_tides, mut next_wind) = (0, 0);
        loop {
            let now = Utc::now().timestamp();
            if now >= next_wind {
                let wind = fetch_wind();
                next_wind = now + if wind.is_some() { WIND_EVERY } else { RETRY };
                if let (Some(w), Ok(mut l)) = (wind, shared.lock()) {
                    l.wind = Some(w);
                }
            }
            if now >= next_tides {
                let tides = fetch_tides();
                next_tides = now + if tides.is_some() { TIDE_EVERY } else { RETRY };
                if let (Some(t), Ok(mut l)) = (tides, shared.lock()) {
                    l.tides = t;
                }
            }
            std::thread::sleep(std::time::Duration::from_secs(5));
        }
    });
    live
}

fn get_json(url: &str) -> Option<Value> {
    let out = Command::new("curl")
        .args(["-fsS", "--max-time", "15", "-A", "minipi/1.0", url])
        .output()
        .ok()?;
    if !out.status.success() {
        return None;
    }
    serde_json::from_slice(&out.stdout).ok()
}

fn utc(t: DateTime<Utc>) -> String {
    t.format("%Y-%m-%dT%H:%M:%SZ").to_string()
}

fn parse_utc(s: &str) -> Option<DateTime<Utc>> {
    DateTime::parse_from_rfc3339(s).ok().map(|t| t.with_timezone(&Utc))
}

/// The highs and lows from 14 hours ago to 40 hours ahead.
pub fn fetch_tides() -> Option<Vec<Tide>> {
    let now = Utc::now();
    let url = format!(
        "https://api-iwls.dfo-mpo.gc.ca/api/v1/stations/{TIDE_STATION}/data?time-series-code=wlp-hilo&from={}&to={}",
        utc(now - Duration::hours(14)),
        utc(now + Duration::hours(40))
    );
    let mut tides: Vec<Tide> = get_json(&url)?
        .as_array()?
        .iter()
        .filter_map(|o| {
            let when = parse_utc(o["eventDate"].as_str()?)?;
            Some(Tide { when, height: o["value"].as_f64()? as f32, high: false })
        })
        .collect();
    if tides.len() < 2 {
        return None;
    }
    tides.sort_by_key(|t| t.when);
    // A high tide is higher than the tide before it (or after it, for the first one).
    for i in 0..tides.len() {
        let other = if i > 0 { tides[i - 1].height } else { tides[1].height };
        tides[i].high = tides[i].height > other;
    }
    Some(tides)
}

/// The station's latest reading from the last 3 hours.
pub fn fetch_wind() -> Option<Wind> {
    let since = utc(Utc::now() - Duration::hours(3));
    let url = format!(
        "https://api.weather.gc.ca/collections/swob-realtime/items?f=json&msc_id-value={WIND_STATION}\
         &datetime={since}/..&sortby=-date_tm-value&limit=1&skipGeometry=true\
         &properties=date_tm-value,air_temp,avg_wnd_spd_10m_pst10mts,avg_wnd_dir_10m_pst10mts,\
         avg_wnd_dir_10m_pst2mts,max_wnd_spd_10m_pst10mts,dwpt_temp"
    );
    let doc = get_json(&url)?;
    let p = &doc["features"][0]["properties"];
    let num = |key: &str| p[key].as_f64().map(|v| v as f32);
    let kmh = num("avg_wnd_spd_10m_pst10mts");
    let temp = num("air_temp");
    Some(Wind {
        kmh,
        gust_kmh: num("max_wnd_spd_10m_pst10mts"),
        // The 10 minute direction only comes every 10 minutes; otherwise the 2 minute one.
        dir: num("avg_wnd_dir_10m_pst10mts").or(num("avg_wnd_dir_10m_pst2mts")).map(|d| d.round() as i32 % 360),
        temp,
        feels: temp.map(|t| feels_like(t, kmh, num("dwpt_temp"))),
        measured: parse_utc(p["date_tm-value"].as_str()?)?,
    })
}

/// The "ressenti", with Environment Canada's formulas: wind chill at 10 °C and below
/// with some wind, humidex from 20 °C (it needs the dew point), otherwise the real temperature.
pub fn feels_like(t: f32, kmh: Option<f32>, dew: Option<f32>) -> f32 {
    if let Some(v) = kmh.filter(|&v| t <= 10.0 && v >= 5.0) {
        let v = v.powf(0.16);
        return (13.12 + 0.6215 * t - 11.37 * v + 0.3965 * t * v).min(t);
    }
    if let Some(dew) = dew.filter(|_| t >= 20.0) {
        let e = 6.11 * (5417.753 * (1.0 / 273.16 - 1.0 / (273.15 + dew))).exp();
        return (t + 0.5555 * (e - 10.0)).max(t);
    }
    t
}

/// The water level at `t`: between a high and a low it follows a smooth S curve
/// (half a cosine wave), within about 10 cm of the official curve.
pub fn height_at(tides: &[Tide], t: DateTime<Utc>) -> Option<f32> {
    tides.windows(2).find(|w| w[0].when <= t && t <= w[1].when).map(|w| {
        let span = (w[1].when - w[0].when).num_seconds() as f32;
        let a = (t - w[0].when).num_seconds() as f32 / span;
        w[0].height + (w[1].height - w[0].height) * (1.0 - (std::f32::consts::PI * a).cos()) / 2.0
    })
}

/// The next high (or low) tide after `t`.
pub fn next(tides: &[Tide], t: DateTime<Utc>, high: bool) -> Option<&Tide> {
    tides.iter().find(|x| x.when > t && x.high == high)
}

/// 16-point compass name for a direction in degrees.
pub fn compass(deg: i32) -> &'static str {
    const NAMES: [&str; 16] = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
    NAMES[((deg.rem_euclid(360) * 100 + 1125) / 2250) as usize % 16]
}

pub fn knots(kmh: f32) -> i32 {
    (kmh / 1.852).round() as i32
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wind_chill_and_humidex() {
        // -10 °C with 20 km/h feels -18; 30 °C with a 20 °C dew point is a humidex of 38.
        assert_eq!(feels_like(-10.0, Some(20.0), None).round(), -18.0);
        assert_eq!(feels_like(30.0, Some(10.0), Some(20.0)).round(), 38.0);
        assert_eq!(feels_like(15.0, Some(30.0), Some(5.0)), 15.0);
    }

    #[test]
    fn compass_names() {
        assert_eq!(compass(0), "N");
        assert_eq!(compass(46), "NE");
        assert_eq!(compass(248), "WSW");
        assert_eq!(compass(355), "N");
    }
}

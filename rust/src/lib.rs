//! Núcleo en Rust del autorruteador de Chip555.
//!
//! Es el A* de `Agent/core/ruteo/busqueda.py` (`buscar_python`) traducido paso a paso: mismos movimientos en el mismo
//! orden, mismas sumas en el mismo orden (los f64 no son asociativos) y el mismo desempate (un contador, como la
//! tupla de heapq). Así los dos devuelven exactamente el mismo camino, y un test lo controla.
//!
//! Hart, Nilsson y Raphael (1968) sobre la idea de Lee (1961); ver docs/REFERENCES.md.

use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::cmp::Ordering;
use std::collections::{BinaryHeap, HashMap, HashSet};
use std::hash::{BuildHasherDefault, Hasher};

/// Tiene que coincidir con VERSION_INTERFAZ de busqueda.py.
const VERSION_INTERFAZ: u32 = 1;

const RAIZ2: f64 = std::f64::consts::SQRT_2;
// (dx, dy, costo, eje): eje 0 = horizontal, 1 = vertical, 2 = diagonal. Mismo orden que _MOVIMIENTOS en Python.
const MOVIMIENTOS: [(i64, i64, f64, u8); 8] = [
    (1, 0, 1.0, 0),
    (-1, 0, 1.0, 0),
    (0, 1, 1.0, 1),
    (0, -1, 1.0, 1),
    (1, 1, RAIZ2, 2),
    (1, -1, RAIZ2, 2),
    (-1, 1, RAIZ2, 2),
    (-1, -1, RAIZ2, 2),
];

/// Hash rápido para claves enteras (el de FxHash), sin dependencias.
#[derive(Default)]
struct Fx(u64);

impl Hasher for Fx {
    fn finish(&self) -> u64 {
        self.0
    }
    fn write(&mut self, bytes: &[u8]) {
        for &b in bytes {
            self.write_u64(b as u64);
        }
    }
    fn write_u64(&mut self, i: u64) {
        self.0 = (self.0.rotate_left(5) ^ i).wrapping_mul(0x517c_c1b7_2722_0a95);
    }
}

type Mapa<V> = HashMap<u64, V, BuildHasherDefault<Fx>>;
type Conjunto = HashSet<u64, BuildHasherDefault<Fx>>;

fn clave(k: u32, i: u64) -> u64 {
    ((k as u64) << 40) | i
}

#[derive(PartialEq)]
struct Abierto {
    f: f64,
    contador: u64,
    estado: u64,
}

impl Eq for Abierto {}

impl Ord for Abierto {
    // BinaryHeap saca el mayor: se invierte para sacar el menor (f, contador), como heapq.
    fn cmp(&self, otro: &Self) -> Ordering {
        otro.f
            .partial_cmp(&self.f)
            .unwrap_or(Ordering::Equal)
            .then_with(|| otro.contador.cmp(&self.contador))
    }
}

impl PartialOrd for Abierto {
    fn partial_cmp(&self, otro: &Self) -> Option<Ordering> {
        Some(self.cmp(otro))
    }
}

/// Polígono con la misma regla par-impar que Poligono.contiene en geometria.py.
struct Poligono {
    pts: Vec<(f64, f64)>,
    caja: (f64, f64, f64, f64),
}

impl Poligono {
    fn nuevo(pts: Vec<(f64, f64)>) -> Self {
        let mut caja = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
        for &(x, y) in &pts {
            caja.0 = caja.0.min(x);
            caja.1 = caja.1.min(y);
            caja.2 = caja.2.max(x);
            caja.3 = caja.3.max(y);
        }
        Poligono { pts, caja }
    }

    fn contiene(&self, x: f64, y: f64) -> bool {
        let c = self.caja;
        if x < c.0 || x > c.2 || y < c.1 || y > c.3 {
            return false;
        }
        let n = self.pts.len();
        let mut dentro = false;
        for a in 0..n {
            let (px, py) = self.pts[a];
            let (qx, qy) = self.pts[(a + 1) % n];
            if (py > y) != (qy > y) {
                let xc = px + (y - py) * (qx - px) / (qy - py);
                if xc > x {
                    dentro = !dentro;
                }
            }
        }
        dentro
    }
}

/// Los arreglos llegan como bytes (array('i').tobytes(): enteros de 32 bits en el orden de la máquina).
fn leer(obj: &Bound<'_, PyBytes>) -> Vec<i32> {
    obj.as_bytes().chunks_exact(4).map(|c| i32::from_ne_bytes([c[0], c[1], c[2], c[3]])).collect()
}

#[pyfunction]
#[pyo3(signature = (ancho, alto, pistas, vias, pistas_fijas, vias_fijas, red_id, inicio, destinos, rellenos,
                    x0, y0, paso, caja, ventana, costo_via, castigo, contramano, giro, max_expansiones))]
#[allow(clippy::too_many_arguments)]
fn buscar(
    py: Python<'_>,
    ancho: i64,
    alto: i64,
    pistas: Vec<Bound<'_, PyBytes>>,
    vias: Bound<'_, PyBytes>,
    pistas_fijas: Option<Vec<Bound<'_, PyBytes>>>,
    vias_fijas: Option<Bound<'_, PyBytes>>,
    red_id: i32,
    inicio: Vec<(u32, u64)>,
    destinos: Vec<(u32, u64)>,
    rellenos: HashMap<u32, Vec<Vec<(f64, f64)>>>,
    x0: f64,
    y0: f64,
    paso: f64,
    caja: (i64, i64, i64, i64),
    ventana: (i64, i64, i64, i64),
    costo_via: f64,
    castigo: f64,
    contramano: f64,
    giro: f64,
    max_expansiones: u64,
) -> PyResult<Option<Vec<(u32, u64)>>> {
    let pistas: Vec<Vec<i32>> = pistas.iter().map(leer).collect();
    let vias = leer(&vias);
    let fijas: Option<Vec<Vec<i32>>> = pistas_fijas.map(|v| v.iter().map(leer).collect());
    let vias_fijas = vias_fijas.map(|v| leer(&v));
    let rellenos: HashMap<u32, Vec<Poligono>> = rellenos
        .into_iter()
        .map(|(k, ps)| (k, ps.into_iter().map(Poligono::nuevo).collect()))
        .collect();
    let objetivos: Conjunto = destinos.iter().map(|&(k, i)| clave(k, i)).collect();
    let r = py.allow_threads(|| {
        a_estrella(
            ancho, alto, &pistas, &vias, fijas.as_deref(), vias_fijas.as_deref(), red_id, &inicio, &objetivos,
            &rellenos, x0, y0, paso, caja, ventana, costo_via, castigo, contramano, giro, max_expansiones,
        )
    });
    Ok(r)
}

#[allow(clippy::too_many_arguments)]
fn a_estrella(
    ancho: i64,
    alto: i64,
    pistas: &[Vec<i32>],
    vias: &[i32],
    fijas: Option<&[Vec<i32>]>,
    vias_fijas: Option<&[i32]>,
    red_id: i32,
    inicio: &[(u32, u64)],
    objetivos: &Conjunto,
    rellenos: &HashMap<u32, Vec<Poligono>>,
    x0: f64,
    y0: f64,
    paso: f64,
    caja: (i64, i64, i64, i64),
    ventana: (i64, i64, i64, i64),
    costo_via: f64,
    castigo: f64,
    contramano: f64,
    giro: f64,
    max_expansiones: u64,
) -> Option<Vec<(u32, u64)>> {
    let w = ancho;
    let _ = alto;
    let ncapas = pistas.len() as u32;
    let (vx0, vy0, vx1, vy1) = ventana;
    let (dx0, dy0, dx1, dy1) = caja;
    let h = |i: u64| -> f64 {
        let x = (i as i64) % w;
        let y = (i as i64) / w;
        let ddx = if x < dx0 { dx0 - x } else if x > dx1 { x - dx1 } else { 0 };
        let ddy = if y < dy0 { dy0 - y } else if y > dy1 { y - dy1 } else { 0 };
        let (mn, mx) = if ddx < ddy { (ddx, ddy) } else { (ddy, ddx) };
        (mx as f64) + (RAIZ2 - 1.0) * (mn as f64)
    };
    let es_destino = |k: u32, i: u64| -> bool {
        if objetivos.contains(&clave(k, i)) {
            return true;
        }
        match rellenos.get(&k) {
            Some(polis) if !polis.is_empty() => {
                let x = x0 + ((i as i64) % w) as f64 * paso;
                let y = y0 + ((i as i64) / w) as f64 * paso;
                polis.iter().any(|p| p.contiene(x, y))
            }
            _ => false,
        }
    };
    // estado → (mejor costo, padre (u64::MAX = ninguno), dirección (-1 = ninguna))
    let mut mejor: Mapa<(f64, u64, i8)> = Mapa::default();
    let mut abiertos: BinaryHeap<Abierto> = BinaryHeap::new();
    let mut contador: u64 = 0;
    for &(k, i) in inicio {
        let s = clave(k, i);
        mejor.insert(s, (0.0, u64::MAX, -1));
        abiertos.push(Abierto { f: h(i), contador, estado: s });
        contador += 1;
    }
    let mascara: u64 = (1u64 << 40) - 1;
    let mut expansiones: u64 = 0;
    while let Some(Abierto { f, estado: s, .. }) = abiertos.pop() {
        let k = (s >> 40) as u32;
        let i = s & mascara;
        let (gs, _, d_actual) = mejor[&s];
        if f - h(i) > gs + 1e-9 {
            continue;
        }
        if es_destino(k, i) {
            let mut camino = Vec::new();
            let mut actual = s;
            loop {
                camino.push(((actual >> 40) as u32, actual & mascara));
                let padre = mejor[&actual].1;
                if padre == u64::MAX {
                    break;
                }
                actual = padre;
            }
            camino.reverse();
            return Some(camino);
        }
        expansiones += 1;
        if expansiones > max_expansiones {
            return None;
        }
        let x = (i as i64) % w;
        let y = (i as i64) / w;
        let arr = &pistas[k as usize];
        let arr_fijo = fijas.map(|f| &f[k as usize]);
        let preferida = (k % 2) as u8;
        for (m, &(mx, my, c, eje)) in MOVIMIENTOS.iter().enumerate() {
            let nx = x + mx;
            let ny = y + my;
            if nx < vx0 || nx > vx1 || ny < vy0 || ny > vy1 {
                continue;
            }
            let j = (ny * w + nx) as u64;
            let v = arr[j as usize];
            let mut costo = c;
            if v != 0 && v != red_id {
                match arr_fijo {
                    None => continue,
                    Some(af) => {
                        let vf = af[j as usize];
                        if vf != 0 && vf != red_id {
                            continue;
                        }
                        costo += castigo;
                    }
                }
            }
            if eje != 2 && eje != preferida {
                costo += contramano;
            }
            if d_actual != -1 && d_actual != m as i8 {
                costo += giro;
            }
            let t = clave(k, j);
            let ng = gs + costo;
            if ng < mejor.get(&t).map_or(f64::INFINITY, |e| e.0) {
                mejor.insert(t, (ng, s, m as i8));
                abiertos.push(Abierto { f: ng + h(j), contador, estado: t });
                contador += 1;
            }
        }
        // vía: cambiar a otra capa en la misma celda
        let vv = vias[i as usize];
        let mut extra_via = 0.0;
        let mut via_ok = vv == 0 || vv == red_id;
        if !via_ok {
            if let Some(vf) = vias_fijas {
                let vfi = vf[i as usize];
                via_ok = vfi == 0 || vfi == red_id;
                extra_via = castigo;
            }
        }
        if via_ok {
            for k2 in 0..ncapas {
                if k2 == k {
                    continue;
                }
                let v2 = pistas[k2 as usize][i as usize];
                let mut extra = extra_via;
                if v2 != 0 && v2 != red_id {
                    match fijas {
                        None => continue,
                        Some(f) => {
                            let vf2 = f[k2 as usize][i as usize];
                            if vf2 != 0 && vf2 != red_id {
                                continue;
                            }
                            extra += castigo;
                        }
                    }
                }
                let t = clave(k2, i);
                let ng = gs + costo_via + extra;
                if ng < mejor.get(&t).map_or(f64::INFINITY, |e| e.0) {
                    mejor.insert(t, (ng, s, -1));
                    abiertos.push(Abierto { f: ng + h(i), contador, estado: t });
                    contador += 1;
                }
            }
        }
    }
    None
}

#[pymodule]
fn chip555_nucleo(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("VERSION_INTERFAZ", VERSION_INTERFAZ)?;
    m.add_function(wrap_pyfunction!(buscar, m)?)?;
    Ok(())
}

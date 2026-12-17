import random
from datetime import datetime

import folium
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from streamlit_folium import st_folium

st.set_page_config(page_title="Smart River Trash Barrier", page_icon="🌊",
                   layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
.block-container{padding-top:1.5rem}
.hero{background:linear-gradient(135deg,#0b3c5d,#1d7874);padding:1.3rem 1.8rem;border-radius:16px;color:#fff;margin-bottom:1rem}
.hero h1{margin:0;font-size:2rem;color:#fff}.hero p{margin:.3rem 0 0;opacity:.88}
.card{border-radius:14px;padding:.8rem 1rem;border:1px solid rgba(128,128,128,.28);background:rgba(128,128,128,.07);margin-bottom:.4rem}
.pill{padding:.15rem .7rem;border-radius:999px;font-weight:600;font-size:.78rem;color:#fff}
.green{background:#2e9e5b}.red{background:#d64545}.orange{background:#e08e0b}.blue{background:#3b82f6}.gray{background:#7b8794}
</style>""", unsafe_allow_html=True)

COLS = {"air": "Ketinggian air (cm)", "sampah": "Sampah (%)", "aliran": "Kecepatan aliran (m/s)",
        "kap": "Kapasitas penampungan (%)"}

# -------------------- Session state --------------------
if "devices" not in st.session_state:
    st.session_state.devices = pd.DataFrame([
        {"ID": "SRB-001", "Nama alat": "Titik Simulasi 01", "Lokasi": "Surabaya", "Latitude": -7.2575, "Longitude": 112.7521,
         COLS["air"]: 35, COLS["sampah"]: 45, COLS["aliran"]: 0.8, COLS["kap"]: 25, "Aktif": True},
        {"ID": "SRB-002", "Nama alat": "Titik Simulasi 02", "Lokasi": "Surabaya Selatan", "Latitude": -7.3050, "Longitude": 112.7340,
         COLS["air"]: 75, COLS["sampah"]: 65, COLS["aliran"]: 1.2, COLS["kap"]: 50, "Aktif": True},
        {"ID": "SRB-003", "Nama alat": "Titik Simulasi 03", "Lokasi": "Sidoarjo", "Latitude": -7.4478, "Longitude": 112.7183,
         COLS["air"]: 130, COLS["sampah"]: 55, COLS["aliran"]: 1.4, COLS["kap"]: 70, "Aktif": True},
    ])
for k, v in (("history", []), ("events", []), ("last_status", {}), ("manual", {})):
    st.session_state.setdefault(k, v)

# -------------------- Sidebar --------------------
with st.sidebar:
    st.header("⚙️ Pengaturan sistem")
    water_limit = st.slider("Batas ketinggian air (cm)", 1, 500, 120)
    trash_limit = st.slider("Batas penumpukan sampah (%)", 1, 100, 80)
    flow_limit = st.slider("Batas kecepatan aliran (m/s)", 0.1, 10.0, 2.0, 0.1)
    cap_limit = st.slider("Batas kapasitas tampung (%)", 1, 100, 70)
    st.caption("Ambang batas dapat diubah untuk menguji respons simulasi.")
    st.divider()
    live = st.toggle("🔴 Simulasi data live", help="Data sensor berubah otomatis")
    interval = st.select_slider("Interval update (detik)", [2, 3, 5, 10], 5)
    if st.button("🗑️ Reset riwayat", use_container_width=True):
        st.session_state.history, st.session_state.events = [], []
        st.session_state.last_status = {}
        st.rerun()


# -------------------- Helpers --------------------
def evaluate_status(water, trash, flow):
    if water >= water_limit or flow >= flow_limit:
        return "MODE KESELAMATAN", 90, "Air atau aliran melewati ambang batas", "red"
    if trash >= trash_limit:
        return "SAMPAH MENUMPUK", 45, "Penumpukan sampah melewati ambang batas", "orange"
    return "NORMAL", 0, "Semua parameter berada di bawah ambang batas", "green"


def resolve(d):
    """Status akhir sebuah alat (memperhitungkan nonaktif & mode manual)."""
    if not bool(d.get("Aktif", True)):
        return "NONAKTIF", None, "Unit dinonaktifkan", "gray"
    auto = evaluate_status(float(d[COLS["air"]]), float(d[COLS["sampah"]]), float(d[COLS["aliran"]]))
    ang = st.session_state.manual.get(d["ID"])
    if ang is not None:
        return "KENDALI MANUAL", ang, "Posisi aktuator ditentukan oleh operator dalam simulasi.", "blue"
    return auto


def tick():
    df = st.session_state.devices
    for i in df.index:
        if not df.loc[i, "Aktif"]:
            continue
        df.loc[i, COLS["air"]] = int(min(500, max(0, df.loc[i, COLS["air"]] + random.randint(-8, 10))))
        df.loc[i, COLS["sampah"]] = int(min(100, max(0, df.loc[i, COLS["sampah"]] + random.randint(-4, 5))))
        df.loc[i, COLS["aliran"]] = round(min(10, max(0, df.loc[i, COLS["aliran"]] + random.uniform(-.2, .25))), 1)
        df.loc[i, COLS["kap"]] = int(min(100, max(0, df.loc[i, COLS["kap"]] + random.randint(-1, 3))))


def log(d, status, ang, msg, force=False):
    now = datetime.now()
    sig = (d["ID"], d[COLS["air"]], d[COLS["sampah"]], d[COLS["aliran"]], d[COLS["kap"]], status)
    sigs = st.session_state.setdefault("sigs", {})
    if force or sigs.get(d["ID"]) != sig:
        sigs[d["ID"]] = sig
        st.session_state.history.append({
            "Waktu": now, "ID alat": d["ID"], "Air (cm)": d[COLS["air"]], "Sampah (%)": d[COLS["sampah"]],
            "Aliran (m/s)": d[COLS["aliran"]], "Kapasitas tampung (%)": d[COLS["kap"]],
            "Status": status, "Aktuator (°)": ang})
    prev = st.session_state.last_status.get(d["ID"])
    if prev != status:
        st.session_state.events.insert(0, {
            "Waktu": now.strftime("%d-%m-%Y %H:%M:%S"), "ID alat": d["ID"],
            "Perubahan": f"{prev or 'Belum ada status'} → {status}", "Keterangan": msg})
        st.session_state.last_status[d["ID"]] = status


def gauge(title, val, mx, thr, unit):
    f = go.Figure(go.Indicator(mode="gauge+number", value=val, title={"text": title}, number={"suffix": unit},
        gauge=dict(axis=dict(range=[0, mx]), bar=dict(color="#1d7874"),
                   threshold=dict(line=dict(color="red", width=4), value=thr))))
    f.update_layout(height=210, margin=dict(l=20, r=20, t=50, b=10))
    return f


@st.fragment(run_every=interval if live else None)
def dashboard():
    if live:
        tick()

    st.markdown('<div class="hero"><h1>🌊 Smart River Trash Barrier</h1>'
                '<p>Dashboard simulasi pemantauan lokasi, kondisi sungai, dan kendali barrier · '
                '<b>MODE SIMULASI</b>: data contoh, belum terhubung ke sensor, ESP32, GPS, atau aktuator nyata.</p></div>',
                unsafe_allow_html=True)

    dev = st.session_state.devices.copy()
    for c in ["Latitude", "Longitude", *COLS.values()]:
        dev[c] = pd.to_numeric(dev[c], errors="coerce")
    dev = dev.dropna(subset=["ID", *COLS.values()]).reset_index(drop=True)
    st.session_state.devices = dev

    results = {}
    for _, d in dev.iterrows():
        results[d["ID"]] = resolve(d)
        s, a, m, _c = results[d["ID"]]
        if s != "NONAKTIF":
            log(d, s, a, m)

    # ---- KPI ----
    vals = list(results.values())
    k = st.columns(5)
    k[0].metric("Total alat", len(vals))
    k[1].metric("🟢 Normal", sum(v[3] == "green" for v in vals))
    k[2].metric("🟠 Sampah menumpuk", sum(v[3] == "orange" for v in vals))
    k[3].metric("🔴 Keselamatan", sum(v[3] == "red" for v in vals))
    k[4].metric("Rata-rata kapasitas", f"{dev[COLS['kap']].mean():.0f}%" if len(dev) else "-")
    for _, d in dev.iterrows():
        s, a, m, c = results[d["ID"]]
        if c == "red":
            st.error(f"🚨 {d['ID']} · {d['Lokasi']}: {m} (air {d[COLS['air']]:.0f} cm, aliran {d[COLS['aliran']]:.1f} m/s)")
        if d["Aktif"] and d[COLS["kap"]] >= 90:
            st.error(f"🗑️ {d['ID']} · {d['Lokasi']}: kapasitas ≥ 90%. Jadwalkan pengambilan sampah.")
        elif d["Aktif"] and d[COLS["kap"]] >= cap_limit:
            st.warning(f"🗑️ {d['ID']} · {d['Lokasi']}: kapasitas mulai tinggi ({d[COLS['kap']]:.0f}%). Persiapkan pengambilan sampah.")

    t_map, t_mon, t_hist, t_data = st.tabs(
        ["🗺️ Peta & Status", "🎛️ Monitoring & Kendali", "📈 Grafik & Riwayat", "📋 Daftar Alat"])

    # ---- Peta ----
    with t_map:
        left, right = st.columns([3, 2])
        valid = dev[dev["Latitude"].between(-90, 90) & dev["Longitude"].between(-180, 180)]
        with left:
            if len(valid):
                fm = folium.Map(location=[valid["Latitude"].mean(), valid["Longitude"].mean()], zoom_start=10,
                                tiles="CartoDB positron", control_scale=True)
                for _, d in valid.iterrows():
                    s, a, m, c = results[d["ID"]]
                    pop = (f"<b>{d['Nama alat']}</b><br>ID: {d['ID']}<br>Lokasi: {d['Lokasi']}<br>"
                           f"Status: <b>{s}</b> ({a if a is not None else '-'}°)<br>Air: {d[COLS['air']]:.0f} cm<br>"
                           f"Sampah: {d[COLS['sampah']]:.0f}%<br>Aliran: {d[COLS['aliran']]:.1f} m/s<br>"
                           f"Kapasitas: {d[COLS['kap']]:.0f}%")
                    clr = {"gray": "gray"}.get(c, c)
                    folium.Marker([d["Latitude"], d["Longitude"]], tooltip=f"{d['ID']} · {s}",
                                  popup=folium.Popup(pop, max_width=280),
                                  icon=folium.Icon(color=clr, icon="tint", prefix="fa")).add_to(fm)
                    folium.Circle([d["Latitude"], d["Longitude"]], radius=1500, color=clr, fill=True,
                                  fill_opacity=.12, weight=1).add_to(fm)
                st_folium(fm, height=460, use_container_width=True, returned_objects=[])
                st.caption("Klik marker untuk melihat detail. Ubah koordinat di tab Daftar Alat.")
            else:
                st.warning("Belum ada koordinat alat yang valid.")
        with right:
            for _, d in dev.iterrows():
                s, a, m, c = results[d["ID"]]
                st.markdown(f'<div class="card"><b>{d["ID"]}</b> · {d["Lokasi"]}'
                            f'<span class="pill {c}" style="float:right">{s}</span><br>'
                            f'<small>Aktuator {a if a is not None else "-"}° · Air {d[COLS["air"]]:.0f} cm · '
                            f'Aliran {d[COLS["aliran"]]:.1f} m/s</small></div>', unsafe_allow_html=True)
                st.progress(int(min(100, max(0, d[COLS["kap"]]))), text=f"Kapasitas tampung {d[COLS['kap']]:.0f}%")

    # ---- Monitoring ----
    with t_mon:
        ids = dev["ID"].astype(str).tolist()
        if not ids:
            st.info("Belum ada alat.")
        else:
            sel = st.segmented_control("Pilih alat yang ingin dimonitoring", ids, default=ids[0], key="sel_dev") or ids[0]
            idx = dev.index[dev["ID"].astype(str) == sel][0]
            cur = dev.loc[idx]
            a_col, b_col = st.columns(2)
            with a_col:
                st.markdown("**Input simulasi sensor**")
                kw = lambda n: f"{n}_{sel}_{int(live)}_{int(cur[COLS[n]]) if live else 0}"
                w = st.slider("Ketinggian air (cm)", 0, 500, int(cur[COLS["air"]]), key=kw("air"))
                t = st.slider("Penumpukan sampah (%)", 0, 100, int(cur[COLS["sampah"]]), key=kw("sampah"))
                f = st.slider("Kecepatan aliran (m/s)", 0.0, 10.0, float(cur[COLS["aliran"]]), 0.1, key=f"fl_{sel}_{float(cur[COLS['aliran']]) if live else 0}")
                cp = st.slider("Kapasitas penampungan (%)", 0, 100, int(cur[COLS["kap"]]), key=kw("kap"))
                for col, v in ((COLS["air"], w), (COLS["sampah"], t), (COLS["aliran"], f), (COLS["kap"], cp)):
                    st.session_state.devices.loc[idx, col] = v
            with b_col:
                st.markdown("**Mode kendali aktuator**")
                mode = st.radio("Pilih mode", ["Otomatis", "Manual"], horizontal=True, key=f"mode_{sel}")
                if mode == "Manual":
                    st.session_state.manual[sel] = st.select_slider("Atur posisi aktuator (°)", [0, 45, 90], 0, key=f"man_{sel}")
                    st.caption("Mode manual hanya simulasi. Tidak menggerakkan perangkat fisik.")
                else:
                    st.session_state.manual.pop(sel, None)
                    st.caption("Posisi aktuator ditentukan otomatis dari ambang batas.")
                row = st.session_state.devices.loc[idx]
                s, a, m, c = resolve(row)
                st.markdown(f'<div class="card" style="text-align:center"><span class="pill {c}">{s}</span>'
                            f'<h1 style="margin:.3rem 0">{a if a is not None else "-"}°</h1>'
                            f'posisi aktuator (simulasi)<br><small>{m}</small></div>', unsafe_allow_html=True)
            g = st.columns(4)
            g[0].plotly_chart(gauge("Air", w, 500, water_limit, " cm"), use_container_width=True, key="g1")
            g[1].plotly_chart(gauge("Sampah", t, 100, trash_limit, "%"), use_container_width=True, key="g2")
            g[2].plotly_chart(gauge("Aliran", f, 10, flow_limit, " m/s"), use_container_width=True, key="g3")
            g[3].plotly_chart(gauge("Kapasitas", cp, 100, cap_limit, "%"), use_container_width=True, key="g4")

    # ---- Grafik ----
    with t_hist:
        hist = pd.DataFrame(st.session_state.history)
        ids = dev["ID"].astype(str).tolist()
        if ids:
            chosen = st.segmented_control("Alat", ids, default=st.session_state.get("sel_dev", ids[0]),
                                          key="hist_dev") or ids[0]
            h = hist[hist["ID alat"] == chosen].sort_values("Waktu").tail(80) if not hist.empty else hist
            if len(h) < 2:
                st.info("Data riwayat belum cukup untuk grafik. Aktifkan **Simulasi data live** di sidebar atau ubah slider sensor.")
            else:
                fig = make_subplots(rows=2, cols=2, shared_xaxes=True, vertical_spacing=.14,
                    subplot_titles=("Ketinggian air (cm)", "Penumpukan sampah (%)",
                                    "Kecepatan aliran (m/s)", "Kapasitas tampung (%)"))
                for col, r, c, clr, thr in [("Air (cm)", 1, 1, "#3b82f6", water_limit),
                                            ("Sampah (%)", 1, 2, "#e08e0b", trash_limit),
                                            ("Aliran (m/s)", 2, 1, "#1d7874", flow_limit),
                                            ("Kapasitas tampung (%)", 2, 2, "#8b5cf6", cap_limit)]:
                    fig.add_trace(go.Scatter(x=h["Waktu"], y=h[col], mode="lines+markers", fill="tozeroy",
                                             line=dict(color=clr), name=col), row=r, col=c)
                    fig.add_hline(y=thr, line_dash="dash", line_color="red", row=r, col=c)
                fig.update_layout(height=520, showlegend=False, margin=dict(t=40, b=10))
                st.plotly_chart(fig, use_container_width=True, key="hist_fig")
                st.caption("Garis merah putus-putus = ambang batas.")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Riwayat pembacaan**")
            if not hist.empty:
                st.dataframe(hist.sort_values("Waktu", ascending=False), use_container_width=True,
                             hide_index=True, height=280)
                st.download_button("⬇️ Unduh riwayat monitoring (CSV)", hist.to_csv(index=False).encode("utf-8-sig"),
                                   "riwayat_smart_river_trash_barrier.csv", "text/csv")
            else:
                st.caption("Belum ada riwayat.")
        with c2:
            st.markdown("**Riwayat peringatan dan perubahan status**")
            if st.session_state.events:
                st.dataframe(pd.DataFrame(st.session_state.events), use_container_width=True,
                             hide_index=True, height=280)
            else:
                st.caption("Belum ada perubahan status.")

    # ---- Daftar alat ----
    with t_data:
        st.caption("Ubah nama, lokasi, koordinat, atau data sensor. Tambah baris untuk alat baru. "
                   "Koordinat berupa latitude/longitude desimal.")
        edited = st.data_editor(
            st.session_state.devices, key="device_table", use_container_width=True, hide_index=True,
            num_rows="dynamic",
            column_config={
                "ID": st.column_config.TextColumn("ID alat", help="Kode unik setiap unit"),
                "Latitude": st.column_config.NumberColumn(format="%.6f"),
                "Longitude": st.column_config.NumberColumn(format="%.6f"),
                COLS["air"]: st.column_config.ProgressColumn("Air (cm)", min_value=0, max_value=500, format="%d"),
                COLS["sampah"]: st.column_config.ProgressColumn("Sampah (%)", min_value=0, max_value=100, format="%d"),
                COLS["aliran"]: st.column_config.NumberColumn("Aliran (m/s)", min_value=0.0, max_value=20.0, format="%.1f"),
                COLS["kap"]: st.column_config.ProgressColumn("Kapasitas (%)", min_value=0, max_value=100, format="%d"),
                "Aktif": st.column_config.CheckboxColumn("Alat aktif?"),
            })
        if not edited.equals(st.session_state.devices):
            st.session_state.devices = edited.copy()
            st.rerun()

    with st.expander("ℹ️ Penjelasan logika kendali"):
        st.markdown(f"""
1. **Mode keselamatan (90°):** ketinggian air ≥ {water_limit} cm atau kecepatan aliran ≥ {flow_limit} m/s.
2. **Sampah menumpuk (45°):** mode keselamatan tidak aktif dan penumpukan sampah ≥ {trash_limit}%.
3. **Normal (0°):** semua parameter di bawah ambang batas.
4. **Prioritas:** mode keselamatan tertinggi.
5. **Manual:** operator dapat memilih 0°, 45°, atau 90° untuk menguji kendali.
""")
    st.caption("Catatan teknis: lokasi pada peta adalah titik contoh di sekitar Surabaya dan Sidoarjo. Riwayat disimpan "
               "sementara selama sesi berjalan. Operasi nyata membutuhkan sensor, GPS terverifikasi, ESP32, aktuator, "
               "jaringan komunikasi, dan pengujian keselamatan.")


dashboard()

import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
from datetime import datetime

st.set_page_config(page_title="Smart River Trash Barrier", page_icon="🌊", layout="wide")

# -------------------- Session state --------------------
if "devices" not in st.session_state:
    st.session_state.devices = pd.DataFrame([
        {"ID": "SRB-001", "Nama alat": "Titik Simulasi 01", "Lokasi": "Surabaya", "Latitude": -7.2575, "Longitude": 112.7521,
         "Ketinggian air (cm)": 35, "Sampah (%)": 45, "Kecepatan aliran (m/s)": 0.8, "Kapasitas penampungan (%)": 25, "Aktif": True},
        {"ID": "SRB-002", "Nama alat": "Titik Simulasi 02", "Lokasi": "Surabaya Selatan", "Latitude": -7.3050, "Longitude": 112.7340,
         "Ketinggian air (cm)": 75, "Sampah (%)": 65, "Kecepatan aliran (m/s)": 1.2, "Kapasitas penampungan (%)": 50, "Aktif": True},
        {"ID": "SRB-003", "Nama alat": "Titik Simulasi 03", "Lokasi": "Sidoarjo", "Latitude": -7.4478, "Longitude": 112.7183,
         "Ketinggian air (cm)": 130, "Sampah (%)": 55, "Kecepatan aliran (m/s)": 1.4, "Kapasitas penampungan (%)": 70, "Aktif": True},
    ])
if "history" not in st.session_state:
    st.session_state.history = []
if "events" not in st.session_state:
    st.session_state.events = []
if "last_status" not in st.session_state:
    st.session_state.last_status = {}

# -------------------- Helpers --------------------
def evaluate_status(water, trash, flow, water_limit, trash_limit, flow_limit):
    # Safety has the highest priority.
    if water >= water_limit or flow >= flow_limit:
        return "MODE KESELAMATAN", 90, "Air atau aliran melewati ambang batas", "red"
    if trash >= trash_limit:
        return "SAMPAH MENUMPUK", 45, "Penumpukan sampah melewati ambang batas", "orange"
    return "NORMAL", 0, "Semua parameter berada di bawah ambang batas", "green"

st.title("🌊 Smart River Trash Barrier")
st.caption("Dashboard simulasi pemantauan lokasi, kondisi sungai, dan kendali barrier")
st.info("MODE SIMULASI: seluruh data sensor, lokasi alat, status, dan gerakan aktuator pada versi ini merupakan data contoh yang dapat diedit. Aplikasi belum terhubung ke sensor fisik, ESP32, GPS, atau aktuator nyata.")

# -------------------- Sidebar settings --------------------
st.sidebar.header("Pengaturan sistem")
water_limit = st.sidebar.number_input("Batas ketinggian air (cm)", min_value=1, max_value=500, value=120)
trash_limit = st.sidebar.slider("Batas penumpukan sampah (%)", min_value=1, max_value=100, value=80)
flow_limit = st.sidebar.number_input("Batas kecepatan aliran (m/s)", min_value=0.1, max_value=10.0, value=2.0, step=0.1)
st.sidebar.caption("Ambang batas dapat diubah untuk menguji respons simulasi.")

# -------------------- Device registry --------------------
st.subheader("1. Daftar alat dan lokasi monitoring")
st.write("Ubah nama lokasi, koordinat, atau data sensor pada tabel. Koordinat harus berupa latitude dan longitude desimal.")

edited = st.data_editor(
    st.session_state.devices,
    key="device_table",
    use_container_width=True,
    hide_index=True,
    num_rows="dynamic",
    column_config={
        "ID": st.column_config.TextColumn("ID alat", help="Kode unik setiap unit"),
        "Nama alat": st.column_config.TextColumn("Nama alat"),
        "Lokasi": st.column_config.TextColumn("Lokasi"),
        "Latitude": st.column_config.NumberColumn("Latitude", format="%.6f"),
        "Longitude": st.column_config.NumberColumn("Longitude", format="%.6f"),
        "Ketinggian air (cm)": st.column_config.NumberColumn("Air (cm)", min_value=0, max_value=1000),
        "Sampah (%)": st.column_config.NumberColumn("Sampah (%)", min_value=0, max_value=100),
        "Kecepatan aliran (m/s)": st.column_config.NumberColumn("Aliran (m/s)", min_value=0.0, max_value=20.0, format="%.1f"),
        "Kapasitas penampungan (%)": st.column_config.NumberColumn("Kapasitas tampung (%)", min_value=0, max_value=100),
        "Aktif": st.column_config.CheckboxColumn("Alat aktif?"),
    },
)
st.session_state.devices = edited.copy()

# Ensure numeric data and avoid invalid rows causing map errors
for col in ["Latitude", "Longitude", "Ketinggian air (cm)", "Sampah (%)", "Kecepatan aliran (m/s)", "Kapasitas penampungan (%)"]:
    st.session_state.devices[col] = pd.to_numeric(st.session_state.devices[col], errors="coerce")

valid_devices = st.session_state.devices.dropna(subset=["Latitude", "Longitude"]).copy()
valid_devices = valid_devices[(valid_devices["Latitude"].between(-90, 90)) & (valid_devices["Longitude"].between(-180, 180))]

# -------------------- Compute status for each device --------------------
status_rows = []
for _, d in st.session_state.devices.iterrows():
    if not bool(d.get("Aktif", True)):
        status_rows.append({"ID": d["ID"], "Status": "NONAKTIF", "Aktuator": "-", "Warna": "gray", "Pesan": "Unit dinonaktifkan"})
    else:
        status, angle, msg, color = evaluate_status(
            float(d["Ketinggian air (cm)"]), float(d["Sampah (%)"]), float(d["Kecepatan aliran (m/s)"]),
            water_limit, trash_limit, flow_limit
        )
        status_rows.append({"ID": d["ID"], "Status": status, "Aktuator": f"{angle}° (simulasi)", "Warna": color, "Pesan": msg})
status_df = pd.DataFrame(status_rows)

# -------------------- Map --------------------
st.subheader("2. Peta lokasi alat")
st.caption("Marker menunjukkan titik lokasi contoh. Ganti koordinat pada tabel di atas dengan lokasi pemasangan sebenarnya.")
if len(valid_devices) > 0:
    center_lat = float(valid_devices["Latitude"].mean())
    center_lon = float(valid_devices["Longitude"].mean())
    fmap = folium.Map(location=[center_lat, center_lon], zoom_start=11, control_scale=True)
    for _, d in valid_devices.iterrows():
        s = status_df[status_df["ID"] == d["ID"]]
        status = s.iloc[0]["Status"] if not s.empty else "Tidak diketahui"
        angle = s.iloc[0]["Aktuator"] if not s.empty else "-"
        color = s.iloc[0]["Warna"] if not s.empty else "gray"
        popup = (f"<b>{d['Nama alat']}</b><br>ID: {d['ID']}<br>Lokasi: {d['Lokasi']}<br>"
                 f"Status: {status}<br>Aktuator: {angle}<br>Air: {d['Ketinggian air (cm)']} cm<br>"
                 f"Sampah: {d['Sampah (%)']}%<br>Aliran: {d['Kecepatan aliran (m/s)']} m/s")
        folium.Marker(
            [float(d["Latitude"]), float(d["Longitude"])],
            tooltip=f"{d['ID']} | {d['Nama alat']} | {status}",
            popup=folium.Popup(popup, max_width=300),
            icon=folium.Icon(color=color if color in ["red", "orange", "green", "gray"] else "blue", icon="info-sign")
        ).add_to(fmap)
    st_folium(fmap, use_container_width=True, height=430, returned_objects=[])
else:
    st.warning("Belum ada koordinat alat yang valid. Isi latitude dan longitude pada tabel.")

# -------------------- Selected device controls --------------------
st.subheader("3. Monitoring dan kendali alat")
if not st.session_state.devices.empty:
    device_options = st.session_state.devices["ID"].astype(str).tolist()
    selected_id = st.selectbox("Pilih alat yang ingin dimonitoring", device_options)
    idx = st.session_state.devices.index[st.session_state.devices["ID"].astype(str) == selected_id][0]
    selected = st.session_state.devices.loc[idx]

    left, right = st.columns([1, 1])
    with left:
        st.markdown("**Input simulasi sensor untuk alat terpilih**")
        water = st.slider("Ketinggian air (cm)", 0, 500, int(selected["Ketinggian air (cm)"]), key=f"water_{selected_id}")
        trash = st.slider("Penumpukan sampah (%)", 0, 100, int(selected["Sampah (%)"]), key=f"trash_{selected_id}")
        flow = st.slider("Kecepatan aliran (m/s)", 0.0, 10.0, float(selected["Kecepatan aliran (m/s)"]), 0.1, key=f"flow_{selected_id}")
        capacity = st.slider("Kapasitas penampungan sampah (%)", 0, 100, int(selected["Kapasitas penampungan (%)"]), key=f"capacity_{selected_id}")
    with right:
        st.markdown("**Mode kendali aktuator**")
        mode = st.radio("Pilih mode", ["Automatic", "Manual"], horizontal=True, key=f"mode_{selected_id}")
        auto_status, auto_angle, auto_message, auto_color = evaluate_status(water, trash, flow, water_limit, trash_limit, flow_limit)
        if mode == "Automatic":
            final_status, actuator_angle, message, status_color = auto_status, auto_angle, auto_message, auto_color
            st.caption("Posisi aktuator ditentukan otomatis dari ambang batas.")
        else:
            actuator_angle = st.select_slider("Atur posisi aktuator", options=[0, 45, 90], value=0, key=f"manual_{selected_id}")
            final_status = "KENDALI MANUAL"
            message = "Posisi aktuator ditentukan oleh operator dalam simulasi."
            status_color = "blue"
            st.caption("Mode manual hanya simulasi. Tidak menggerakkan perangkat fisik.")

    # Save selected unit inputs back to the editable registry
    st.session_state.devices.loc[idx, "Ketinggian air (cm)"] = water
    st.session_state.devices.loc[idx, "Sampah (%)"] = trash
    st.session_state.devices.loc[idx, "Kecepatan aliran (m/s)"] = flow
    st.session_state.devices.loc[idx, "Kapasitas penampungan (%)"] = capacity

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Ketinggian air", f"{water} cm")
    m2.metric("Penumpukan sampah", f"{trash}%")
    m3.metric("Kecepatan aliran", f"{flow:.1f} m/s")
    m4.metric("Kapasitas tampung", f"{capacity}%")

    if status_color == "red":
        st.error(f"{final_status} | Aktuator: {actuator_angle}° | {message}")
    elif status_color == "orange":
        st.warning(f"{final_status} | Aktuator: {actuator_angle}° | {message}")
    elif status_color == "green":
        st.success(f"{final_status} | Aktuator: {actuator_angle}° | {message}")
    else:
        st.info(f"{final_status} | Aktuator: {actuator_angle}° | {message}")

    if capacity >= 90:
        st.error("Kapasitas penampungan mencapai 90% atau lebih. Jadwalkan pengambilan sampah.")
    elif capacity >= 70:
        st.warning("Kapasitas penampungan mulai tinggi. Persiapkan pengambilan sampah.")

    # Record history only when measured values/state change
    signature = (selected_id, water, trash, round(flow, 2), capacity, mode, actuator_angle, final_status)
    last_sig = st.session_state.get("last_signature")
    if signature != last_sig:
        now = datetime.now()
        st.session_state.history.append({
            "Waktu": now, "ID alat": selected_id, "Air (cm)": water, "Sampah (%)": trash,
            "Aliran (m/s)": flow, "Kapasitas tampung (%)": capacity,
            "Mode": mode, "Status": final_status, "Aktuator (°)": actuator_angle
        })
        st.session_state.last_signature = signature

    previous = st.session_state.last_status.get(selected_id)
    if previous != final_status:
        st.session_state.events.insert(0, {
            "Waktu": datetime.now().strftime("%d-%m-%Y %H:%M:%S"),
            "ID alat": selected_id,
            "Perubahan": f"{previous or 'Belum ada status'} → {final_status}",
            "Keterangan": message
        })
        st.session_state.last_status[selected_id] = final_status

# -------------------- Fleet status --------------------
st.subheader("4. Status seluruh alat")
if not status_df.empty:
    display_status = st.session_state.devices[["ID", "Nama alat", "Lokasi", "Aktif"]].merge(status_df, on="ID", how="left")
    st.dataframe(display_status, use_container_width=True, hide_index=True)

# -------------------- Charts and logs --------------------
st.subheader("5. Grafik monitoring dan riwayat")
if st.session_state.history:
    hist = pd.DataFrame(st.session_state.history)
    chosen_hist = st.selectbox("Pilih alat untuk melihat grafik riwayat", hist["ID alat"].unique().tolist(), key="history_device")
    h = hist[hist["ID alat"] == chosen_hist].copy().sort_values("Waktu")
    chart_col1, chart_col2 = st.columns(2)
    with chart_col1:
        st.markdown("**Ketinggian air dan penumpukan sampah**")
        st.line_chart(h.set_index("Waktu")[["Air (cm)", "Sampah (%)"]])
    with chart_col2:
        st.markdown("**Kecepatan aliran dan kapasitas tampung**")
        st.line_chart(h.set_index("Waktu")[["Aliran (m/s)", "Kapasitas tampung (%)"]])
    st.markdown("**Riwayat pembacaan**")
    st.dataframe(h.sort_values("Waktu", ascending=False), use_container_width=True, hide_index=True)
    csv = hist.to_csv(index=False).encode("utf-8-sig")
    st.download_button("Unduh riwayat monitoring (CSV)", csv, "riwayat_smart_river_trash_barrier.csv", "text/csv")
else:
    st.caption("Riwayat akan mulai tercatat ketika nilai simulasi atau mode kendali berubah.")

st.subheader("6. Riwayat peringatan dan perubahan status")
if st.session_state.events:
    st.dataframe(pd.DataFrame(st.session_state.events), use_container_width=True, hide_index=True)
else:
    st.caption("Belum ada perubahan status yang tercatat.")

with st.expander("Penjelasan logika kendali"):
    st.markdown("""
    1. **Mode keselamatan:** jika ketinggian air ≥ batas air atau kecepatan aliran ≥ batas aliran, aktuator disimulasikan pada 90°.
    2. **Sampah menumpuk:** jika kondisi keselamatan tidak aktif dan penumpukan sampah ≥ batas sampah, aktuator disimulasikan pada 45°.
    3. **Normal:** jika seluruh parameter di bawah ambang batas, aktuator disimulasikan pada 0°.
    4. **Prioritas:** mode keselamatan memiliki prioritas tertinggi.
    5. **Manual:** operator dapat memilih 0°, 45°, atau 90° untuk menguji kendali manual.
    """)

st.caption("Catatan teknis: lokasi awal pada peta adalah titik contoh di sekitar Surabaya dan Sidoarjo, bukan lokasi perangkat yang benar-benar terpasang. Riwayat disimpan sementara selama sesi aplikasi berjalan. Data akan hilang ketika sesi di-reset atau aplikasi dimulai ulang. Untuk operasi nyata diperlukan sensor, GPS/lokasi terverifikasi, ESP32, aktuator, jaringan komunikasi, dan pengujian keselamatan.")

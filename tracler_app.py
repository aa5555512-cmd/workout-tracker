from datetime import date
import gspread
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="學生訓練紀錄管理系統 (Google Sheets)",
    page_icon="📝",
    layout="wide",
)

# ------------------------------------------------------------------------------
# 1. Google Sheets 連線與快取層
# ------------------------------------------------------------------------------
SPREADSHEET_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1sdvmR4ou6AyWFBtckO8jtvC-NVsF2VkBGaZXGWNlu7k/edit?gid=0#gid=0"
)

DEFAULT_EXERCISES = [
    {"name": "槓鈴臥推", "category": "上肢"},
    {"name": "槓鈴划船", "category": "上肢"},
    {"name": "啞鈴肩推", "category": "上肢"},
    {"name": "滑輪下拉", "category": "上肢"},
    {"name": "槓鈴深蹲", "category": "下肢"},
    {"name": "相撲硬舉", "category": "下肢"},
    {"name": "保加利亞分腿蹲", "category": "下肢"},
    {"name": "羅馬尼亞硬舉", "category": "下肢"},
]


@st.cache_resource(show_spinner=False)
def get_spreadsheet():
  scopes = [
      "https://www.googleapis.com/auth/spreadsheets",
      "https://www.googleapis.com/auth/drive",
  ]
  if "gcp_service_account" in st.secrets:
    creds_dict = dict(st.secrets["gcp_service_account"])
    if "\\n" in creds_dict.get("private_key", ""):
      creds_dict["private_key"] = creds_dict["private_key"].replace(
          "\\n", "\n"
      )
    gc = gspread.service_account_from_dict(creds_dict, scopes=scopes)
  else:
    gc = gspread.service_account(filename="credentials.json", scopes=scopes)
  return gc.open_by_url(SPREADSHEET_URL)


@st.cache_resource(show_spinner=False)
def get_worksheet(worksheet_name: str):
  sh = get_spreadsheet()
  try:
    return sh.worksheet(worksheet_name)
  except gspread.WorksheetNotFound:
    return sh.add_worksheet(title=worksheet_name, rows=100, cols=20)


@st.cache_data(ttl=600, show_spinner=False)
def fetch_worksheet_df(worksheet_name: str) -> pd.DataFrame:
  try:
    ws = get_worksheet(worksheet_name)
    data = ws.get_all_values()
    if not data or len(data) <= 1:
      return pd.DataFrame()
    header = [str(col).strip() for col in data[0]]
    rows = data[1:]
    df = pd.DataFrame(rows, columns=header)
    return df.dropna(how="all").reset_index(drop=True)
  except Exception as e:
    st.sidebar.error(f"讀取 {worksheet_name} 異常：{e}")
    return pd.DataFrame()


def clear_data_cache():
  fetch_worksheet_df.clear()


def clear_all_caches():
  clear_data_cache()
  get_worksheet.clear()
  get_spreadsheet.clear()


def append_single_log(new_row_dict: dict) -> bool:
  try:
    ws = get_worksheet("workout_logs")
    row_values = [
        new_row_dict.get("student_name", ""),
        new_row_dict.get("log_date", ""),
        new_row_dict.get("exercise_name", ""),
        int(new_row_dict.get("set_num", 1)),
        float(new_row_dict.get("weight", 0.0)),
        int(new_row_dict.get("reps", 1)),
        new_row_dict.get("note", ""),
    ]
    ws.append_row(row_values, value_input_option="USER_ENTERED")
    clear_data_cache()
    return True
  except Exception as e:
    st.error(f"儲存組數失敗：{e}")
    return False


def save_full_dataframe(df: pd.DataFrame, worksheet_name: str) -> bool:
  try:
    ws = get_worksheet(worksheet_name)
    ws.clear()
    if not df.empty:
      values = [df.columns.tolist()] + df.fillna("").astype(object).values.tolist()
      ws.update(range_name="A1", values=values, value_input_option="USER_ENTERED")
    clear_data_cache()
    return True
  except Exception as e:
    st.error(f"寫入 {worksheet_name} 失敗：{e}")
    return False


@st.cache_data(ttl=600, show_spinner=False)
def load_exercises_df() -> pd.DataFrame:
  df = fetch_worksheet_df("exercises")
  if df.empty or "name" not in df.columns:
    default_df = pd.DataFrame(DEFAULT_EXERCISES)
    if save_full_dataframe(default_df, "exercises"):
      return default_df
    return default_df
  return df


def get_exercise_sort_key(ex_name: str):
  if any(k in ex_name for k in ["臥推", "握推", "夾胸", "伏地挺身"]):
    return (1, ex_name)
  if any(k in ex_name for k in ["深蹲", "腿推", "分腿蹲", "跨步蹲"]):
    return (2, ex_name)
  if any(k in ex_name for k in ["硬舉", "早安", "臀推"]):
    return (3, ex_name)
  if any(k in ex_name for k in ["肩推", "過頂推", "側平舉", "平舉"]):
    return (4, ex_name)
  if any(k in ex_name for k in ["划船", "下拉", "引體向上", "滑輪拉"]):
    return (5, ex_name)
  return (6, ex_name)


def normalize_logs_df(raw_logs: pd.DataFrame) -> pd.DataFrame:
  if raw_logs.empty:
    return pd.DataFrame()

  df = raw_logs.copy()
  col_map = {}
  if "student_name" not in df.columns and "學生姓名" in df.columns:
    col_map["學生姓名"] = "student_name"
  if "log_date" not in df.columns and "訓練日期" in df.columns:
    col_map["訓練日期"] = "log_date"
  if "exercise_name" not in df.columns and "動作名稱" in df.columns:
    col_map["動作名稱"] = "exercise_name"

  if col_map:
    df = df.rename(columns=col_map)

  for required_col, default_val in [
      ("student_name", ""),
      ("log_date", ""),
      ("exercise_name", ""),
      ("set_num", 1),
      ("weight", 0.0),
      ("reps", 1),
      ("note", ""),
  ]:
    if required_col not in df.columns:
      df[required_col] = default_val

  df["student_name"] = df["student_name"].astype(str).str.strip()
  df["log_date"] = df["log_date"].astype(str).str.strip()
  df["exercise_name"] = df["exercise_name"].astype(str).str.strip()
  df["note"] = df["note"].fillna("").astype(str)
  df["set_num"] = (
      pd.to_numeric(df["set_num"], errors="coerce").fillna(1).astype(int)
  )
  df["weight"] = (
      pd.to_numeric(df["weight"], errors="coerce").fillna(0.0).astype(float)
  )
  df["reps"] = (
      pd.to_numeric(df["reps"], errors="coerce").fillna(1).astype(int)
  )
  return df


# ------------------------------------------------------------------------------
# 2. 側邊欄：學生名單、新增項目與快取刷新
# ------------------------------------------------------------------------------
st.sidebar.title("👥 學生管理")

if st.sidebar.button("🔄 同步最新資料", use_container_width=True):
  with st.spinner("正在同步 Google Sheets 資料..."):
    clear_data_cache()
  st.rerun()

with st.sidebar.expander("⚙️ 連線維護"):
  st.caption("僅在連線逾時或更新憑證／權限後使用")
  if st.button("重建 Google Sheets 連線", use_container_width=True):
    with st.spinner("正在重新建立連線..."):
      clear_all_caches()
    st.rerun()

with st.spinner("正在載入名單與動作庫..."):
  students_df = fetch_worksheet_df("students")
  exercises_df = load_exercises_df()

student_list = []
name_col = None
if not students_df.empty:
  if "name" in students_df.columns:
    name_col = "name"
  elif "姓名" in students_df.columns:
    name_col = "姓名"

if name_col:
  student_list = sorted({
      str(s).strip()
      for s in students_df[name_col].dropna().tolist()
      if str(s).strip()
  })

with st.sidebar.expander("➕ 新增學生姓名"):
  new_student = st.text_input("輸入新學生姓名")
  if st.button("確認新增學生"):
    name_clean = new_student.strip()
    if not name_clean:
      st.sidebar.error("姓名不能為空白！")
    elif name_clean in student_list:
      st.sidebar.warning("該學生姓名已存在！")
    else:
      new_row = pd.DataFrame([{"name": name_clean}])
      if not students_df.empty and name_col:
        updated_students = pd.concat(
            [
                students_df[[name_col]].rename(columns={name_col: "name"}),
                new_row,
            ],
            ignore_index=True,
        )
      else:
        updated_students = new_row
      if save_full_dataframe(updated_students, "students"):
        st.sidebar.success(f"已成功新增：{name_clean}")
        st.rerun()

with st.sidebar.expander("🏋 新增動作項目"):
  new_exercise = st.text_input("輸入新動作名稱")
  new_cat = st.selectbox("動作分類", ["上肢", "下肢", "核心", "全身/其他"])
  if st.button("確認新增動作"):
    ex_clean = new_exercise.strip()
    current_exercises = (
        exercises_df["name"].astype(str).tolist()
        if "name" in exercises_df.columns
        else []
    )
    if not ex_clean:
      st.sidebar.error("動作名稱不能為空白！")
    elif ex_clean in current_exercises:
      st.sidebar.warning("該動作名稱已存在！")
    else:
      new_ex_row = pd.DataFrame([{"name": ex_clean, "category": new_cat}])
      updated_exercises = pd.concat(
          [exercises_df, new_ex_row], ignore_index=True
      )
      if save_full_dataframe(updated_exercises, "exercises"):
        st.sidebar.success(f"已成功新增：{ex_clean}")
        st.rerun()

if not student_list:
  st.info(
      "👈 目前 Google Sheets 內尚未讀取到學生名單，請先在左側邊欄新增學生姓名！"
  )
  st.stop()

query_student = st.query_params.get("student", None)
default_student_idx = 0
if query_student and query_student in student_list:
  default_student_idx = student_list.index(query_student)


def on_student_change():
  st.query_params["student"] = st.session_state["student_radio"]


selected_student = st.sidebar.radio(
    "選擇要記錄的學生：",
    student_list,
    index=default_student_idx,
    key="student_radio",
    on_change=on_student_change,
)
if st.query_params.get("student") != selected_student:
  st.query_params["student"] = selected_student

# ------------------------------------------------------------------------------
# 3. 主畫面與資料準備
# ------------------------------------------------------------------------------
head_col1, head_col2 = st.columns([3, 1])
with head_col1:
  st.title(f"📋 {selected_student} 的訓練日誌")
with head_col2:
  if st.button("🔄 同步刷新", key="top_refresh_btn", use_container_width=True):
    with st.spinner("正在同步最新資料..."):
      clear_data_cache()
    st.rerun()

raw_exercises = (
    exercises_df["name"].dropna().astype(str).str.strip().tolist()
    if "name" in exercises_df.columns
    else []
)
exercise_options = sorted(
    {ex for ex in raw_exercises if ex}, key=get_exercise_sort_key
)
if not exercise_options:
  exercise_options = [item["name"] for item in DEFAULT_EXERCISES]

with st.spinner("正在載入訓練紀錄..."):
  all_logs = normalize_logs_df(fetch_worksheet_df("workout_logs"))

if not all_logs.empty:
  student_logs = all_logs[all_logs["student_name"] == selected_student].copy()
else:
  student_logs = pd.DataFrame()

tab1, tab2, tab3 = st.tabs(
    ["✍️ 記錄當日訓練", "📊 歷史單日彙總", "🏆 三項 1RM 進步追蹤"]
)

# ==================== Tab 1: 記錄當日訓練 ====================
with tab1:
  col_date, _ = st.columns([1, 2])
  with col_date:
    training_date = st.date_input("訓練日期", value=date.today())

  date_str = str(training_date)
  st.subheader(f"記錄 {date_str} 的動作組數")

  query_exercise = st.query_params.get("exercise", None)
  default_ex_idx = 0
  if query_exercise and query_exercise in exercise_options:
    default_ex_idx = exercise_options.index(query_exercise)

  def on_exercise_change():
    st.query_params["exercise"] = st.session_state["select_ex_box"]

  active_ex = st.selectbox(
      "選擇訓練動作",
      exercise_options,
      index=default_ex_idx,
      key="select_ex_box",
      on_change=on_exercise_change,
  )
  if st.query_params.get("exercise") != active_ex:
    st.query_params["exercise"] = active_ex

  auto_next_set = 1
  auto_weight = 60.0
  auto_reps = 8

  if not student_logs.empty:
    ex_history = student_logs[
        (student_logs["log_date"] == date_str)
        & (student_logs["exercise_name"] == active_ex)
    ]
    if not ex_history.empty:
      auto_next_set = len(ex_history) + 1
      last_row = ex_history.iloc[-1]
      auto_weight = float(last_row["weight"])
      auto_reps = int(last_row["reps"])

  with st.form("set_form", clear_on_submit=False):
    c1, c2, c3, c4 = st.columns([1, 1, 1, 2])
    with c1:
      set_num = st.number_input(
          "第幾組 (Set)", min_value=1, max_value=30, value=auto_next_set, step=1
      )
    with c2:
      weight = st.number_input(
          "重量 (kg)",
          min_value=0.0,
          max_value=500.0,
          value=float(auto_weight),
          step=0.5,
      )
    with c3:
      reps = st.number_input(
          "次數 (Reps)",
          min_value=1,
          max_value=100,
          value=int(auto_reps),
          step=1,
      )
    with c4:
      note = st.text_input("備註 (RPE/握距/調整)", placeholder="選填，例如 RPE 8")

    submitted = st.form_submit_button(
        f"💾 儲存【{active_ex}】第 {set_num} 組", use_container_width=True
    )

    if submitted:
      with st.spinner("正在寫入組數..."):
        success = append_single_log({
            "student_name": selected_student,
            "log_date": date_str,
            "exercise_name": active_ex,
            "set_num": int(set_num),
            "weight": float(weight),
            "reps": int(reps),
            "note": str(note) if note else "",
        })
      if success:
        st.success(
            f"已成功儲存：{active_ex} 第 {set_num} 組 - {weight} kg x {reps} 次"
        )
        st.rerun()

  st.divider()
  st.subheader(f"📅 {date_str} 今日已完成組數（可直接在表格內修改或刪除）")

  if not student_logs.empty:
    today_mask = student_logs["log_date"] == date_str
    today_df = student_logs[today_mask].copy().reset_index(drop=True)
  else:
    today_mask = pd.Series(dtype=bool)
    today_df = pd.DataFrame()

  if not today_df.empty:
    display_cols = ["exercise_name", "set_num", "weight", "reps", "note"]
    edited_df = st.data_editor(
        today_df[display_cols],
        column_config={
            "exercise_name": st.column_config.SelectboxColumn(
                "動作名稱", options=exercise_options, required=True
            ),
            "set_num": st.column_config.NumberColumn(
                "組數", min_value=1, max_value=30, step=1, required=True
            ),
            "weight": st.column_config.NumberColumn(
                "重量 (kg)",
                min_value=0.0,
                max_value=500.0,
                step=0.5,
                required=True,
            ),
            "reps": st.column_config.NumberColumn(
                "次數", min_value=1, max_value=100, step=1, required=True
            ),
            "note": st.column_config.TextColumn("備註"),
        },
        num_rows="dynamic",
        use_container_width=True,
        key="today_editor",
    )

    if st.button("💾 儲存修改至 Google Sheets", type="primary"):
      with st.spinner("正在更新今日組數..."):
        other_student_logs = student_logs[~today_mask].copy()
        other_all_logs = (
            all_logs[all_logs["student_name"] != selected_student].copy()
            if not all_logs.empty
            else pd.DataFrame()
        )

        clean_edited = edited_df.dropna(subset=["exercise_name"]).copy()
        clean_edited["student_name"] = selected_student
        clean_edited["log_date"] = date_str
        clean_edited["set_num"] = (
            pd.to_numeric(clean_edited["set_num"], errors="coerce")
            .fillna(1)
            .astype(int)
        )
        clean_edited["weight"] = (
            pd.to_numeric(clean_edited["weight"], errors="coerce")
            .fillna(0.0)
            .astype(float)
        )
        clean_edited["reps"] = (
            pd.to_numeric(clean_edited["reps"], errors="coerce")
            .fillna(1)
            .astype(int)
        )
        clean_edited["note"] = clean_edited["note"].fillna("").astype(str)

        final_logs = pd.concat(
            [other_all_logs, other_student_logs, clean_edited],
            ignore_index=True,
        )
        saved = save_full_dataframe(final_logs, "workout_logs")

      if saved:
        st.success("今日組數已成功更新！")
        st.rerun()
  else:
    st.caption("今天尚未新增任何組數紀錄。")

# ==================== Tab 2: 歷史單日彙總 ====================
with tab2:
  st.subheader(f"📈 {selected_student} 的歷史累積紀錄（單日動作彙總）")

  if not student_logs.empty:
    summary_df = (
        student_logs.groupby(["log_date", "exercise_name"], as_index=False)
        .agg(
            當日總組數=("set_num", "count"),
            平均重量_kg=("weight", lambda x: round(float(x.mean()), 1)),
            平均次數=("reps", lambda x: round(float(x.mean()), 1)),
        )
        .rename(columns={"log_date": "日期", "exercise_name": "動作名稱"})
        .sort_values(by=["日期", "動作名稱"], ascending=[False, True])
    )

    filter_ex = st.selectbox(
        "篩選動作：", ["全部"] + summary_df["動作名稱"].unique().tolist()
    )

    if filter_ex != "全部":
      view_df = summary_df[summary_df["動作名稱"] == filter_ex].copy()
      st.dataframe(view_df, use_container_width=True)
      st.line_chart(data=view_df.sort_values("日期"), x="日期", y="平均重量_kg")
    else:
      st.dataframe(summary_df, use_container_width=True)

    csv = summary_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label=f"⬇️ 匯出 {selected_student} 的歷史單日彙總日誌 (CSV)",
        data=csv,
        file_name=f"{selected_student}_歷史單日動作彙總.csv",
        mime="text/csv",
    )
  else:
    st.info("該學生尚無歷史紀錄。")

# ==================== Tab 3: 三項 1RM 進步追蹤 ====================
with tab3:
  st.subheader(f"🏆 {selected_student} 的 SBD 三項推估 1RM 進步追蹤")
  st.caption(
      "💡 推估公式採用 Epley 公式：`重量 × (1 + 次數 / 30)`，次數為 1 時即為實測 1RM。"
  )

  target_exercises = ["槓鈴深蹲", "相撲硬舉", "槓鈴臥推"]
  sbd_logs = (
      student_logs[student_logs["exercise_name"].isin(target_exercises)].copy()
      if not student_logs.empty
      else pd.DataFrame()
  )

  if not sbd_logs.empty:
    sbd_logs["e1RM"] = sbd_logs.apply(
        lambda r: (
            round(float(r["weight"]), 1)
            if int(r["reps"]) == 1
            else round(float(r["weight"]) * (1 + int(r["reps"]) / 30.0), 1)
        ),
        axis=1,
    )

    idx_max = sbd_logs.groupby(["log_date", "exercise_name"])["e1RM"].idxmax()
    daily_max_df = sbd_logs.loc[idx_max].copy().sort_values("log_date")

    col_sq, col_dl, col_bp = st.columns(3)
    cards = [
        ("槓鈴深蹲", col_sq, "🏋️ 深蹲 PR"),
        ("相撲硬舉", col_dl, "⚡ 相撲硬舉 PR"),
        ("槓鈴臥推", col_bp, "💪 臥推 PR"),
    ]

    for ex_name, col_obj, label_text in cards:
      ex_data = daily_max_df[daily_max_df["exercise_name"] == ex_name]
      with col_obj:
        if not ex_data.empty:
          best_1rm = ex_data["e1RM"].max()
          best_row = ex_data[ex_data["e1RM"] == best_1rm].iloc[0]
          col_obj.metric(
              label=label_text,
              value=f"{best_1rm} kg",
              help=(
                  f"於 {best_row['log_date']} 達成 ({best_row['weight']}kg x"
                  f" {best_row['reps']}下)"
              ),
          )
        else:
          col_obj.metric(label=label_text, value="尚無資料")

    st.divider()

    st.subheader("📊 1RM 進步趨勢長條圖")
    st.bar_chart(
        data=daily_max_df,
        x="log_date",
        y="e1RM",
        color="exercise_name",
        stack=False,
    )

    st.subheader("📋 三項訓練課最高表現紀錄明細")
    display_sbd = (
        daily_max_df.rename(
            columns={
                "log_date": "訓練日期",
                "exercise_name": "動作名稱",
                "weight": "當日最高組重量 (kg)",
                "reps": "次數",
                "e1RM": "當日推估 1RM (kg)",
            }
        )[[
            "訓練日期",
            "動作名稱",
            "當日最高組重量 (kg)",
            "次數",
            "當日推估 1RM (kg)",
        ]]
        .sort_values(by=["訓練日期", "動作名稱"], ascending=[False, True])
    )
    st.dataframe(display_sbd, use_container_width=True)
  else:
    st.info(
        "目前尚未記錄到任何「槓鈴深蹲」、「相撲硬舉」或「槓鈴臥推」的組數資料。"
    )

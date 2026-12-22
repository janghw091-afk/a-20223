import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, roc_auc_score,
    f1_score, precision_score, recall_score, confusion_matrix, roc_curve
)

# 1. 페이지 기본 설정
st.set_page_config(
    page_title="상어 물림 사고 데이터 분석 및 치명률 예측",
    page_icon="🦈",
    layout="wide"
)

# 한글 폰트 깨짐 방지 (영문 레이블 병기 권장)
plt.rcParams['axes.unicode_minus'] = False

# 활동 그룹화 함수
def group_activity(act: str) -> str:
    act = str(act).strip().upper()
    if any(k in act for k in ['SURF', 'BODYBOARD', 'BOOGIE', 'PADDLE']):
        return 'Surfing / Boarding'
    elif 'SPEARFISH' in act:
        return 'Spearfishing'
    elif 'FISH' in act:
        return 'Fishing'
    elif 'SWIM' in act:
        return 'Swimming'
    elif any(k in act for k in ['SCUBA', 'DIVE', 'DIVING', 'FREEDIV']):
        return 'Diving'
    elif 'SNORKEL' in act:
        return 'Snorkeling'
    elif any(k in act for k in ['BATH', 'WAD', 'STAND', 'WALK']):
        return 'Bathing / Wading / Standing'
    elif any(k in act for k in ['BOAT', 'KAYAK', 'CANOE', 'SAIL', 'ROW', 'SHIP']):
        return 'Boating / Kayaking'
    else:
        return 'Other'

@st.cache_data
def load_and_prepare_data():
    train_df = pd.read_csv('train.csv')
    test_df = pd.read_csv('test.csv')

    for df in (train_df, test_df):
        df['Country_c'] = df['Country'].astype(str).str.strip().str.upper()
        df['Area_c'] = df['Area'].astype(str).str.strip().str.upper()
        df['Activity_g'] = df['Activity'].apply(group_activity)
        df['Target'] = (df['Fatal (Y/N)'].astype(str).str.strip().str.upper() == 'Y').astype(int)

    # 데이터 누수 방지를 위해 train.csv 기준으로만 희소 지역(15건 미만) -> OTHER 처리
    valid_countries = set(train_df['Country_c'].value_counts().loc[lambda x: x >= 15].index)
    valid_areas = set(train_df['Area_c'].value_counts().loc[lambda x: x >= 15].index)

    for df in (train_df, test_df):
        df['Country_g'] = df['Country_c'].where(df['Country_c'].isin(valid_countries), 'OTHER')
        df['Area_g'] = df['Area_c'].where(df['Area_c'].isin(valid_areas), 'OTHER')

    return train_df, test_df, sorted(valid_countries), sorted(valid_areas)

@st.cache_resource
def train_model(train_df):
    X_train = train_df[['Country_g', 'Area_g', 'Activity_g']]
    y_train = train_df['Target']

    # 생존 오예측(실제 사망을 생존으로 예측하는 FN)을 줄이기 위해 class_weight='balanced' 적용
    model = Pipeline([
        ('ohe', OneHotEncoder(handle_unknown='ignore', sparse_output=False)),
        ('clf', RandomForestClassifier(
            n_estimators=200,
            max_depth=12,
            class_weight='balanced',
            random_state=42
        ))
    ])
    model.fit(X_train, y_train)
    return model

# 데이터 및 모델 로드
try:
    train_df, test_df, valid_countries, valid_areas = load_and_prepare_data()
except FileNotFoundError:
    st.error("train.csv 또는 test.csv 파일을 찾을 수 없습니다. 같은 폴더에 파일을 업로드해 주세요.")
    st.stop()

model = train_model(train_df)

# 사이드바 설정
st.sidebar.title("⚙️ 예측 설정")
threshold = st.sidebar.slider(
    "사망(위험) 판정 임계값 (Threshold)",
    min_value=0.10,
    max_value=0.80,
    value=0.50,
    step=0.05,
    help="값을 낮출수록 사망(Y)을 생존(N)으로 놓치는 생존 오예측(FN)이 더욱 줄어듭니다."
)
st.sidebar.info(
    "💡 본 모델은 **생존 오예측(FN)**을 줄이는 데 초점을 맞춘 "
    "`RandomForestClassifier(class_weight='balanced')`입니다."
)

# 헤더
st.title("🦈 상어 물림 사고 데이터 분석 & 치명률 예측 웹앱")
st.markdown(
    "Kaggle `attacks.csv` 데이터를 기반으로 전처리·탐색적 분석(EDA)을 수행하고, "
    "**국가(`Country`), 지역(`Area`), 활동(`Activity`)**을 입력해 사고 시 **생존/사망 여부와 확률**을 예측하는 보고서입니다."
)

tab1, tab2, tab3, tab4 = st.tabs([
    "1. 데이터 요약 & 전처리",
    "2. 탐색적 데이터 분석 (EDA)",
    "3. 모델 성능 (생존 오예측 최소화)",
    "4. 실시간 치명률 예측기"
])

# --- TAB 1: 데이터 요약 & 전처리 ---
with tab1:
    st.header("데이터 정제 과정 요약")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("원본 행 수", "25,723행")
    col2.metric("빈 행·더미 제거 후", "6,302행")
    col3.metric("결측·이상치 제거 후", "4,720행")
    col4.metric("학습 / 테스트 (8:2)", f"{len(train_df)} / {len(test_df)}행")

    st.markdown("""
    ### 수행한 전처리 단계
    1. **빈 행 삭제:** 전체 컬럼이 비어 있는 행(17,020행)과 날짜·국가·유형 등 사건 정보가 없는 더미 행(2,401행)을 삭제하여 유효 사건 **6,302건** 확보
    2. **결측치 삭제:** 핵심 변수(`Country`, `Area`, `Location`, `Activity`, `Fatal (Y/N)`)에 결측치가 있는 **1,550행** 삭제 (**4,752건**)
    3. **이상치 제거:** 종속변수 `Fatal (Y/N)` 내 오입력(`UNKNOWN` 30건, `M` 1건, `2017` 1건) 총 **32행** 제거 (**4,720건**, 생존 `N` 3,701건 / 사망 `Y` 1,019건)
    4. **데이터 분할 (Stratified 8:2):** 클래스 불균형(생존 78.4% vs 사망 21.6%)을 유지한 채 `train.csv`(3,776건)와 `test.csv`(944건)로 분할
    5. **범주 통합:** `train.csv` 기준으로 15건 미만 희소 국가·지역은 `OTHER`로 묶고, 활동(`Activity`)은 키워드 기반으로 **9개 그룹**으로 통합
    """)

# --- TAB 2: EDA ---
with tab2:
    st.header("주요 변수 분포 및 치명률 분석")
    c1, c2 = st.columns(2)

    all_df = pd.concat([train_df, test_df], ignore_index=True)

    with c1:
        st.subheader("상위 10개 국가별 사고 건수")
        top_c = all_df['Country_c'].value_counts().head(10).sort_values()
        fig, ax = plt.subplots(figsize=(6, 4))
        top_c.plot(kind='barh', color='#2b6cb0', ax=ax)
        ax.set_xlabel("Incidents")
        ax.set_title("Top 10 Countries by Incidents")
        st.pyplot(fig)

    with c2:
        st.subheader("활동 그룹별 치명률 (%)")
        act_fatal = (
            all_df.groupby('Activity_g')['Target']
            .mean()
            .mul(100)
            .sort_values()
        )
        fig, ax = plt.subplots(figsize=(6, 4))
        act_fatal.plot(kind='barh', color='#c53030', ax=ax)
        ax.set_xlabel("Fatality Rate (%)")
        ax.set_title("Fatality Rate by Activity Group")
        st.pyplot(fig)

    st.subheader("주요 상관관계 요약 (vs Fatal Y/N)")
    st.dataframe(pd.DataFrame([
        {"컬럼명": "Activity", "지표": "Cramér's V", "값": 0.4416, "활용": "핵심 독립변수"},
        {"컬럼명": "Area", "지표": "Cramér's V", "값": 0.4182, "활용": "핵심 독립변수"},
        {"컬럼명": "Country", "지표": "Cramér's V", "값": 0.3749, "활용": "핵심 독립변수"},
        {"컬럼명": "Injury", "지표": "Cramér's V", "값": 0.6288, "활용": "제외 (데이터 누수)"},
        {"컬럼명": "Year", "지표": "Point-Biserial r", "값": -0.3648, "활용": "참고 (최근일수록 치명률 감소)"},
        {"컬럼명": "Age", "지표": "Point-Biserial r", "값": -0.0043, "활용": "상관관계 없음"},
    ]), use_container_width=True)

# --- TAB 3: 모델 성능 ---
with tab3:
    st.header("테스트셋(test.csv, 944건) 평가 결과")
    X_test = test_df[['Country_g', 'Area_g', 'Activity_g']]
    y_test = test_df['Target']

    y_prob = model.predict_proba(X_test)[:, 1]
    y_pred = (y_prob >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_test, y_pred).ravel()

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("ROC-AUC", f"{roc_auc_score(y_test, y_prob):.3f}")
    m2.metric("재현율 (Recall, 사망 탐지)", f"{recall_score(y_test, y_pred)*100:.1f}%")
    m3.metric("생존 오예측 (FN)", f"{fn}건", delta=f"전체 사망 {fn+tp}건 중")
    m4.metric("균형 정확도", f"{balanced_accuracy_score(y_test, y_pred)*100:.1f}%")
    m5.metric("정확도 (Accuracy)", f"{accuracy_score(y_test, y_pred)*100:.1f}%")

    col_cm, col_roc = st.columns(2)
    with col_cm:
        st.subheader(f"혼동 행렬 (임계값 = {threshold:.2f})")
        fig, ax = plt.subplots(figsize=(5, 4))
        cm = np.array([[tn, fp], [fn, tp]])
        sns.heatmap(
            cm, annot=True, fmt='d', cmap='Blues',
            xticklabels=['Pred: Survive (N)', 'Pred: Fatal (Y)'],
            yticklabels=['Actual: Survive (N)', 'Actual: Fatal (Y)'],
            ax=ax
        )
        ax.set_title("Confusion Matrix")
        st.pyplot(fig)

    with col_roc:
        st.subheader("ROC 곡선")
        fpr, tpr, _ = roc_curve(y_test, y_prob)
        fig, ax = plt.subplots(figsize=(5, 4))
        ax.plot(fpr, tpr, label=f"AUC = {roc_auc_score(y_test, y_prob):.3f}", color='#2b6cb0')
        ax.plot([0, 1], [0, 1], linestyle='--', color='gray')
        ax.set_xlabel("False Positive Rate")
        ax.set_ylabel("True Positive Rate (Recall)")
        ax.set_title("ROC Curve")
        ax.legend()
        st.pyplot(fig)

# --- TAB 4: 실시간 예측기 ---
with tab4:
    st.header("국가 · 지역 · 활동별 생존/사망 예측기")
    c_in, a_in, act_in = st.columns(3)

    with c_in:
        sel_country = st.selectbox("국가 (Country)", valid_countries + ['OTHER'], index=valid_countries.index('USA') if 'USA' in valid_countries else 0)
    with a_in:
        sel_area = st.selectbox("지역 (Area)", valid_areas + ['OTHER'], index=valid_areas.index('FLORIDA') if 'FLORIDA' in valid_areas else 0)
    with act_in:
        activity_options = [
            'Surfing / Boarding', 'Swimming', 'Fishing', 'Spearfishing',
            'Diving', 'Snorkeling', 'Bathing / Wading / Standing',
            'Boating / Kayaking', 'Other'
        ]
        sel_activity = st.selectbox("활동 (Activity)", activity_options)

    if st.button("예측 실행", type="primary"):
        inp = pd.DataFrame([{
            'Country_g': sel_country,
            'Area_g': sel_area,
            'Activity_g': sel_activity
        }])
        probs = model.predict_proba(inp)[0]
        p_survive, p_fatal = probs[0] * 100, probs[1] * 100

        if probs[1] >= threshold:
            st.error(f"⚠️ 예측 결과: **사망 위험(Y)** — 임계값 {threshold*100:.0f}% 이상")
        else:
            st.success(f"✅ 예측 결과: **생존(N)** — 임계값 {threshold*100:.0f}% 미만")

        r1, r2 = st.columns(2)
        r1.metric("생존 확률 (N)", f"{p_survive:.1f}%")
        r2.metric("사망 위험 점수 (Y, balanced 기준)", f"{p_fatal:.1f}%")
        st.progress(min(max(float(probs[1]), 0.0), 1.0))
        st.caption(
            "※ `class_weight='balanced'` 모델은 생존 오예측(FN)을 줄이기 위해 "
            "사망 위험 점수를 보수적(높게)으로 산출합니다."
        )

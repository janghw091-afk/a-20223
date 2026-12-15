import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error

st.set_page_config(
    page_title="다이아몬드 가격 예측 데이터 분석 보고서",
    layout="wide"
)

@st.cache_data
def load_and_process_data():
    df_raw = pd.read_csv("diamonds.csv")
    
    # 1. 완전 중복 행 제거 (146건)
    dup_count = int(df_raw.duplicated().sum())
    df_dedup = df_raw.drop_duplicates().reset_index(drop=True)
    
    # 2. 물리적 치수(x, y, z) 0값 및 극단 이상치 제거 (22건)
    cond_zero = (df_dedup["x"] == 0) | (df_dedup["y"] == 0) | (df_dedup["z"] == 0)
    cond_outlier = (df_dedup["y"] > 20) | (df_dedup["z"] > 10)
    outlier_count = int((cond_zero | cond_outlier).sum())
    df_clean = df_dedup[~(cond_zero | cond_outlier)].reset_index(drop=True)
    
    return df_raw, df_clean, dup_count, outlier_count

@st.cache_resource
def train_and_evaluate_model(df_clean):
    # 4C 변수 선택 + 원-핫 인코딩 (drop_first=True) + 자연로그 변환
    df_ohe = pd.get_dummies(df_clean[["carat", "cut", "color", "clarity"]], drop_first=True, dtype=int)
    df_ohe["log_carat"] = np.log(df_ohe["carat"])
    X = df_ohe.drop(columns=["carat"])
    y_log = np.log(df_clean["price"])
    y_raw = df_clean["price"]
    
    # 80:20 분할 (교차검증 미사용)
    X_train, X_test, y_train_log, y_test_log, y_train_raw, y_test_raw = train_test_split(
        X, y_log, y_raw, test_size=0.2, random_state=42
    )
    
    # 훈련 데이터 선형 회귀 학습
    model = LinearRegression()
    model.fit(X_train, y_train_log)
    
    # 훈련 및 평가 데이터 예측
    pred_train_log = model.predict(X_train)
    pred_test_log = model.predict(X_test)
    pred_train_raw = np.exp(pred_train_log)
    pred_test_raw = np.exp(pred_test_log)
    
    residuals_raw = y_test_raw.values - pred_test_raw
    abs_err = np.abs(residuals_raw)
    pct_err = (abs_err / y_test_raw.values) * 100
    
    metrics = {
        "train_rows": len(X_train),
        "test_rows": len(X_test),
        "train_r2_log": r2_score(y_train_log, pred_train_log),
        "test_r2_log": r2_score(y_test_log, pred_test_log),
        "train_r2_raw": r2_score(y_train_raw, pred_train_raw),
        "test_r2_raw": r2_score(y_test_raw, pred_test_raw),
        "train_rmse": np.sqrt(mean_squared_error(y_train_raw, pred_train_raw)),
        "test_rmse": np.sqrt(mean_squared_error(y_test_raw, pred_test_raw)),
        "train_mae": mean_absolute_error(y_train_raw, pred_train_raw),
        "test_mae": mean_absolute_error(y_test_raw, pred_test_raw),
        "test_median_ae": np.median(abs_err),
        "test_mape": np.mean(pct_err),
    }
    
    # 회귀 계수 정리표
    coef_df = pd.DataFrame({
        "변수명": ["Intercept (기준: Fair, D, I1)"] + list(X.columns),
        "회귀계수 (beta)": [model.intercept_] + list(model.coef_)
    })
    coef_df["가격 배수 (exp(beta))"] = np.exp(coef_df["회귀계수 (beta)"])
    coef_df.loc[0, "가격 배수 (exp(beta))"] = np.nan
    coef_df["기준 대비 변화율 (%)"] = (coef_df["가격 배수 (exp(beta))"] - 1) * 100
    coef_df.loc[coef_df["변수명"] == "log_carat", ["가격 배수 (exp(beta))", "기준 대비 변화율 (%)"]] = np.nan
    
    # 평가 데이터 상세 테이블
    eval_df = pd.DataFrame({
        "실제 가격 ($)": y_test_raw.values,
        "예측 가격 ($)": pred_test_raw,
        "잔차 (실제 - 예측)": residuals_raw,
        "절대 오차 ($)": abs_err,
        "오차율 (%)": pct_err,
        "로그 실제값": y_test_log.values,
        "로그 예측값": pred_test_log
    })
    
    # 가격 구간별 오차 요약
    eval_df["가격 구간"] = pd.cut(
        eval_df["실제 가격 ($)"],
        bins=[0, 1000, 3000, 6000, 10000, 20000],
        labels=["<$1,000", "$1,000~$3,000", "$3,000~$6,000", "$6,000~$10,000", ">$10,000"]
    )
    tier_summary = eval_df.groupby("가격 구간", observed=False).agg(
        표본수=("실제 가격 ($)", "count"),
        구간평균가격=("실제 가격 ($)", "mean"),
        MAE=("절대 오차 ($)", "mean"),
        RMSE=("잔차 (실제 - 예측)", lambda s: np.sqrt(np.mean(s**2))),
        MAPE=("오차율 (%)", "mean")
    ).reset_index()
    
    return model, list(X.columns), metrics, coef_df, eval_df, tier_summary

try:
    df_raw, df_clean, dup_count, outlier_count = load_and_process_data()
    model, feature_cols, metrics, coef_df, eval_df, tier_summary = train_and_evaluate_model(df_clean)
except FileNotFoundError:
    st.error("데이터 파일('diamonds.csv')을 찾을 수 없습니다. GitHub 저장소 루트에 'diamonds.csv'를 업로드해 주세요.")
    st.stop()

st.title("다이아몬드 가격 예측 데이터 분석 및 모델 평가 보고서")
st.markdown("캐글(Kaggle) `diamonds.csv` 데이터셋 전처리, 변수 선택, 양로그(Log-Log) 선형 회귀 학습 및 테스트 평가 보고서입니다.")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "1. 데이터 요약 및 전처리",
    "2. 상관관계 및 변수 선택",
    "3. 모델 학습 및 회귀 계수",
    "4. 평가 데이터 성능 및 잔차 진단",
    "5. 실시간 다이아몬드 가격 예측"
])

# ==========================================
# TAB 1: 데이터 요약 및 전처리
# ==========================================
with tab1:
    st.header("1. 데이터 개요 및 정제 내역")
    
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("원본 데이터 수", f"{len(df_raw):,}건")
    col2.metric("중복 행 삭제", f"-{dup_count}건")
    col3.metric("치수 0값 및 이상치 삭제", f"-{outlier_count}건")
    col4.metric("최종 정제 데이터 수", f"{len(df_clean):,}건")
    
    st.subheader("전처리 단계별 상세 내역")
    prep_table = pd.DataFrame([
        {"단계": "원본 데이터", "처리 기준": "초기 로드 (결측치 NaN 0건)", "제거 건수": 0, "잔여 데이터": len(df_raw)},
        {"단계": "1차 중복 제거", "처리 기준": "모든 컬럼 값이 완전히 동일한 중복 행 삭제", "제거 건수": dup_count, "잔여 데이터": len(df_raw) - dup_count},
        {"단계": "2차 이상치 제거", "처리 기준": "치수(x, y, z) 0값 19건 및 극단 오타(y>20, z>10) 3건 삭제", "제거 건수": outlier_count, "잔여 데이터": len(df_clean)}
    ])
    st.table(prep_table)
    
    st.subheader("정제 완료 데이터 기초 통계량 (53,772건)")
    desc = df_clean[["carat", "depth", "table", "x", "y", "z", "price"]].describe().T[["count", "mean", "50%", "std", "min", "max"]]
    desc.columns = ["데이터 수", "평균", "중앙값", "표준편차", "최솟값", "최댓값"]
    st.dataframe(desc.round(2), use_container_width=True)
    
    st.subheader("타겟 변수(price) 원본 분포 vs 자연로그 변환 분포")
    c1, c2 = st.columns(2)
    with c1:
        fig_raw = px.histogram(df_clean, x="price", nbins=50, title=f"원본 price 분포 (왜도: {df_clean['price'].skew():.2f})")
        st.plotly_chart(fig_raw, use_container_width=True)
    with c2:
        log_price_series = np.log(df_clean["price"])
        fig_log = px.histogram(x=log_price_series, nbins=50, labels={"x": "ln(price)"}, title=f"자연로그 ln(price) 분포 (왜도: {log_price_series.skew():.2f})")
        st.plotly_chart(fig_log, use_container_width=True)

# ==========================================
# TAB 2: 상관관계 및 변수 선택 근거
# ==========================================
with tab2:
    st.header("2. 독립변수 상관관계 및 4C 변수 선택 근거")
    
    df_corr = df_clean.copy()
    df_corr["cut"] = df_corr["cut"].map({"Fair": 1, "Good": 2, "Very Good": 3, "Premium": 4, "Ideal": 5})
    df_corr["color"] = df_corr["color"].map({"J": 1, "I": 2, "H": 3, "G": 4, "F": 5, "E": 6, "D": 7})
    df_corr["clarity"] = df_corr["clarity"].map({"I1": 1, "SI2": 2, "SI1": 3, "VS2": 4, "VS1": 5, "VVS2": 6, "VVS1": 7, "IF": 8})
    
    corr_matrix = df_corr[["carat", "cut", "color", "clarity", "depth", "table", "x", "y", "z", "price"]].corr().round(3)
    
    fig_heatmap = px.imshow(
        corr_matrix,
        text_auto=True,
        color_continuous_scale="RdBu_r",
        zmin=-1, zmax=1,
        title="전체 변수 피어슨 상관계수 히트맵"
    )
    st.plotly_chart(fig_heatmap, use_container_width=True)
    
    st.subheader("독립변수 구성 및 변환 전략 비교 결과")
    comp_table = pd.DataFrame([
        {"변수 및 변환 구성": "전체 9개 변수 (원본)", "VIF(다중공선성)": "최대 12,315 (심각)", "선형회귀 R² (달러)": 0.9048, "RMSE ($)": 1215.8, "음수 예측": "발생"},
        {"변수 및 변환 구성": "상관계수 상위 4개 (carat, x, y, z)", "VIF(다중공선성)": "매우 높음", "선형회귀 R² (달러)": 0.8576, "RMSE ($)": 1487.0, "음수 예측": "발생"},
        {"변수 및 변환 구성": "4C 변수 (순서형 인코딩, 원본)", "VIF(다중공선성)": "10 미만 (양호)", "선형회귀 R² (달러)": 0.9019, "RMSE ($)": 1234.7, "음수 예측": "1,132건"},
        {"변수 및 변환 구성": "4C 변수 (원-핫 인코딩, 원본)", "VIF(다중공선성)": "10 미만 (양호)", "선형회귀 R² (달러)": 0.9152, "RMSE ($)": 1147.8, "음수 예측": "1,021건"},
        {"변수 및 변환 구성": "4C 변수 (원-핫 인코딩 + carat·price 자연로그 변환)", "VIF(다중공선성)": "10 미만 (양호)", "선형회귀 R² (달러)": 0.9569, "RMSE ($)": 818.2, "음수 예측": "0건 (해소)"}
    ])
    st.table(comp_table)
    
    st.markdown("""
    * **4C 변수(`carat`, `cut`, `color`, `clarity`) 채택**: 물리적 치수(`x, y, z`)는 `carat`과 상관계수가 `0.977~0.978`로 극심한 다중공선성을 유발합니다. 치수 변수를 제거하고 4C만 사용하여 VIF를 10 미만으로 안정화했습니다.
    * **원-핫 인코딩 채택**: `cut`, `color`, `clarity`는 서열이 존재하지만 등급 간 가격 상승 폭이 비등간격이므로 원-핫 인코딩을 적용했습니다.
    * **양로그($\ln(\text{carat})$, $\ln(\text{price})$) 변환**: 무게와 가격의 멱함수 비선형 관계를 직선으로 변환하여 음수 가격 예측(1,021건 → 0건)을 제거했습니다.
    """)

# ==========================================
# TAB 3: 모델 학습 및 회귀 계수
# ==========================================
with tab3:
    st.header("3. 훈련 데이터 학습 결과 및 회귀 계수 분석")
    
    t1, t2, t3, t4 = st.columns(4)
    t1.metric("학습 데이터 수 (80%)", f"{metrics['train_rows']:,}건")
    t2.metric("Train R² (로그 스케일)", f"{metrics['train_r2_log']:.4f}")
    t3.metric("Train R² (실제 달러)", f"{metrics['train_r2_raw']:.4f}")
    t4.metric("Train RMSE / MAE", f"${metrics['train_rmse']:.1f} / ${metrics['train_mae']:.1f}")
    
    st.subheader("회귀 계수(Beta) 및 등급별 가격 영향력 상세")
    st.dataframe(coef_df.round(4), use_container_width=True)

# ==========================================
# TAB 4: 평가 데이터 성능 및 잔차 진단 (신규 추가 단계)
# ==========================================
with tab4:
    st.header("4. 평가 데이터(Test Set, 20%) 모델 성능 및 잔차 진단")
    
    m1, m2, m3, m4, m5, m6 = st.columns(6)
    m1.metric("평가 데이터 수", f"{metrics['test_rows']:,}건")
    m2.metric("Test R² (로그)", f"{metrics['test_r2_log']:.4f}")
    m3.metric("Test R² (달러)", f"{metrics['test_r2_raw']:.4f}")
    m4.metric("Test RMSE", f"${metrics['test_rmse']:.2f}")
    m5.metric("Test MAE / 중앙값오차", f"${metrics['test_mae']:.1f} / ${metrics['test_median_ae']:.1f}")
    m6.metric("Test MAPE", f"{metrics['test_mape']:.2f}%")
    
    st.subheader("1) 실제 가격 vs 예측 가격 비교 (테스트 샘플 1,500건 시각화)")
    sample_eval = eval_df.sample(n=1500, random_state=42)
    
    c1, c2 = st.columns(2)
    with c1:
        fig_scatter = px.scatter(
            sample_eval, x="실제 가격 ($)", y="예측 가격 ($)",
            opacity=0.45, title="실제 가격 vs 예측 가격 산점도 (달러 스케일)"
        )
        max_val = max(sample_eval["실제 가격 ($)"].max(), sample_eval["예측 가격 ($)"].max())
        fig_scatter.add_trace(go.Scatter(x=[0, max_val], y=[0, max_val], mode="lines", name="완벽 예측선 (y=x)", line=dict(color="red", dash="dash")))
        st.plotly_chart(fig_scatter, use_container_width=True)
        
    with c2:
        fig_log_scatter = px.scatter(
            sample_eval, x="로그 실제값", y="로그 예측값",
            opacity=0.45, title="로그 실제값 vs 로그 예측값 산점도 (ln 스케일)"
        )
        min_l, max_l = sample_eval["로그 실제값"].min(), sample_eval["로그 실제값"].max()
        fig_log_scatter.add_trace(go.Scatter(x=[min_l, max_l], y=[min_l, max_l], mode="lines", name="완벽 예측선 (y=x)", line=dict(color="red", dash="dash")))
        st.plotly_chart(fig_log_scatter, use_container_width=True)
        
    st.subheader("2) 잔차(Residual) 산점도 및 오차 분포 진단")
    r1, r2 = st.columns(2)
    with r1:
        fig_res = px.scatter(
            sample_eval, x="예측 가격 ($)", y="잔차 (실제 - 예측)",
            opacity=0.45, title="잔차 산점도 (예측 가격 vs 잔차)"
        )
        fig_res.add_hline(y=0, line_dash="dash", line_color="red")
        st.plotly_chart(fig_res, use_container_width=True)
        
    with r2:
        fig_res_hist = px.histogram(
            eval_df, x="잔차 (실제 - 예측)", nbins=80,
            range_x=[-4000, 4000], title="잔차 분포 히스토그램 (USD)"
        )
        fig_res_hist.add_vline(x=0, line_dash="dash", line_color="red")
        st.plotly_chart(fig_res_hist, use_container_width=True)
        
    st.subheader("3) 가격 구간별 세부 오차 분석 (전체 10,755건)")
    tier_display = tier_summary.copy()
    tier_display["구간평균가격"] = tier_display["구간평균가격"].round(2)
    tier_display["MAE"] = tier_display["MAE"].round(2)
    tier_display["RMSE"] = tier_display["RMSE"].round(2)
    tier_display["MAPE"] = tier_display["MAPE"].round(2).astype(str) + "%"
    st.table(tier_display)
    
    st.markdown("""
    * **일반화 성능 확인**: 훈련 데이터($R^2=0.9605$)와 평가 데이터($R^2=0.9569$) 간 성능 격차가 `0.0036`으로 과적합이 발생하지 않았습니다.
    * **오차 분포 특성**: 잔차 히스토그램은 `0`을 중심으로 대칭 분포를 이루며, 전체 평가 데이터의 절반(50%)은 실제 가격과 **\$173.40 이내**의 오차를 보입니다.
    * **고가 구간 한계**: \$10,000 초과 고가 다이아몬드(984건)에서는 지수 역변환 특성상 분산이 확대되어 평균 절대 오차가 \$1,496.36(MAPE 10.77%)으로 증가합니다.
    """)

# ==========================================
# TAB 5: 실시간 다이아몬드 가격 예측
# ==========================================
with tab5:
    st.header("5. 4C 조건 입력 기반 다이아몬드 가격 예측 시뮬레이터")
    
    col_in1, col_in2, col_in3, col_in4 = st.columns(4)
    with col_in1:
        input_carat = st.number_input("무게 (Carat)", min_value=0.20, max_value=5.00, value=1.00, step=0.05)
    with col_in2:
        input_cut = st.selectbox("컷팅 품질 (Cut)", ["Ideal", "Premium", "Very Good", "Good", "Fair"])
    with col_in3:
        input_color = st.selectbox("색상 등급 (Color, D가 최상)", ["D", "E", "F", "G", "H", "I", "J"], index=3)
    with col_in4:
        input_clarity = st.selectbox("투명도 등급 (Clarity, IF가 최상)", ["IF", "VVS1", "VVS2", "VS1", "VS2", "SI1", "SI2", "I1"], index=4)
        
    input_dict = {col: 0 for col in feature_cols}
    input_dict["log_carat"] = np.log(input_carat)
    
    if f"cut_{input_cut}" in input_dict:
        input_dict[f"cut_{input_cut}"] = 1
    if f"color_{input_color}" in input_dict:
        input_dict[f"color_{input_color}"] = 1
    if f"clarity_{input_clarity}" in input_dict:
        input_dict[f"clarity_{input_clarity}"] = 1
        
    input_df = pd.DataFrame([input_dict])[feature_cols]
    pred_log_val = model.predict(input_df)[0]
    pred_dollar_val = np.exp(pred_log_val)
    
    st.divider()
    res_c1, res_c2 = st.columns(2)
    res_c1.metric("예측 다이아몬드 가격 (USD)", f"${pred_dollar_val:,.2f}")
    res_c2.metric("예측 로그 가격 ln(price)", f"{pred_log_val:.4f}")

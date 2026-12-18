# 대기열 등록 비교

환경 {'UTC': '2026-12-15T16:25:30.732081+00:00', 'kernel': '6.18.58.1-microsoft-standard-WSL2', 'cpu': 8, 'docker': '29.3.1', 'memory': 'MemTotal:       16123548 kB', 'k6': 'k6 v2.0.0 (commit/8c3be52cc1, go1.26.3, linux/amd64)', 'java': 'openjdk version "25.0.5.1" 2026-11-17'}
원시 출력 raw/phase6/compare-20261215T162530Z-pcdeb_qw

queue.js 전체 흐름 · 1000/100 · 0/10/30초에 1000/500/500명 · Phase 6 공통 시드와 예열 · WorkerTimer · Tomcat 200/100 · JVM -Xms1g -Xmx1g -XX:ActiveProcessorCount=8 · Hikari 1초 간격

변형 | git ref | SHA256 | Hikari max/min
---|---|---|---
before | e45dce0394bb54a0bf6717914ffcf0d7e532b692 | 0790b503da7877a912dfc746ce63e185935be3bb6c4fb1c5ce7671718472427c | 10/10
after | e45dce0394bb54a0bf6717914ffcf0d7e532b692 + 작업 트리 | 8007e186f18364d8f21d2f912626af1a5ec93ce0649a16bfd7c369b7f661e5cd | 10/10
before-pool50 | e45dce0394bb54a0bf6717914ffcf0d7e532b692 | 0790b503da7877a912dfc746ce63e185935be3bb6c4fb1c5ce7671718472427c | 50/50

지연 단위는 ms. 첫 파도는 최초 register 시작부터 5초 미만이며 시작은 완료 시각에서 duration과 blocked를 뺀 값이다.

순번 | 회차 | 변형 | register p95 | register p99 | 첫 파도 p95 | status p95 | enter p95 | seat p95 | purchase p95 | 5xx | 비409 오류 | active 최대 | pending 최대 | 첫 파도 건수 | 유효 | audit
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
1 | 1 | before | 3080.79 | 3393.83 | 3281.28 | 625.99 | 35.57 | 42.13 | 66.83 | 0.00 | 0.00 | 10.00 | 164.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
2 | 1 | after | 1126.63 | 1273.26 | 1181.18 | 379.13 | 49.93 | 45.65 | 66.31 | 0.00 | 0.00 | 10.00 | 66.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
3 | 1 | before-pool50 | 1894.77 | 2220.32 | 2039.86 | 747.54 | 219.28 | 50.45 | 69.33 | 0.00 | 0.00 | 28.00 | 0.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
4 | 2 | after | 1902.84 | 2407.23 | 2262.30 | 478.71 | 190.35 | 49.98 | 65.48 | 0.00 | 0.00 | 10.00 | 158.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
5 | 2 | before-pool50 | 1943.06 | 2128.13 | 2030.44 | 681.33 | 188.21 | 56.12 | 77.70 | 0.00 | 0.00 | 34.00 | 1.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
6 | 2 | before | 2413.71 | 3043.64 | 2700.48 | 598.85 | 427.01 | 52.94 | 65.94 | 0.00 | 0.00 | 10.00 | 171.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
7 | 3 | before-pool50 | 1343.37 | 1562.12 | 1450.96 | 704.51 | 154.23 | 53.72 | 76.92 | 0.00 | 0.00 | 50.00 | 51.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
8 | 3 | before | 2594.76 | 3168.79 | 2961.88 | 718.10 | 169.31 | 89.69 | 190.65 | 0.00 | 0.00 | 10.00 | 156.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
9 | 3 | after | 1749.74 | 2051.36 | 1886.31 | 550.67 | 196.44 | 149.04 | 444.12 | 0.00 | 0.00 | 10.00 | 85.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}

회차 요약 및 before 대비 변화율 (%) · (변형 / before − 1) × 100 · 기준값 0 또는 유효 회차 부족 시 —

통계 | 변형 | register p95 | register p99 | 첫 파도 p95 | status p95 | enter p95 | seat p95 | purchase p95 | 5xx | 비409 오류 | active 최대 | pending 최대
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
평균 | before | 2696.42 | 3202.09 | 2981.22 | 647.65 | 210.63 | 61.59 | 107.81 | 0.00 | 0.00 | 10.00 | 163.67
평균 | after | 1593.07 | 1910.62 | 1776.60 | 469.50 | 145.57 | 81.56 | 191.97 | 0.00 | 0.00 | 10.00 | 103.00
평균 | before-pool50 | 1727.06 | 1970.19 | 1840.42 | 711.13 | 187.24 | 53.43 | 74.65 | 0.00 | 0.00 | 37.33 | 17.33
평균 변화율 (%) | after | -40.92 | -40.33 | -40.41 | -27.51 | -30.89 | 32.42 | 78.07 | — | — | 0.00 | -37.07
평균 변화율 (%) | before-pool50 | -35.95 | -38.47 | -38.27 | 9.80 | -11.10 | -13.24 | -30.75 | — | — | 273.33 | -89.41
중앙값 | before | 2594.76 | 3168.79 | 2961.88 | 625.99 | 169.31 | 52.94 | 66.83 | 0.00 | 0.00 | 10.00 | 164.00
중앙값 | after | 1749.74 | 2051.36 | 1886.31 | 478.71 | 190.35 | 49.98 | 66.31 | 0.00 | 0.00 | 10.00 | 85.00
중앙값 | before-pool50 | 1894.77 | 2128.13 | 2030.44 | 704.51 | 188.21 | 53.72 | 76.92 | 0.00 | 0.00 | 34.00 | 1.00
중앙값 변화율 (%) | after | -32.57 | -35.26 | -36.31 | -23.53 | 12.43 | -5.59 | -0.79 | — | — | 0.00 | -48.17
중앙값 변화율 (%) | before-pool50 | -26.98 | -32.84 | -31.45 | 12.54 | 11.17 | 1.48 | 15.10 | — | — | 240.00 | -99.39

저장소 루트에서 재현

`backend/loadtest/queue/run-register-compare.sh --repeats 3 --order before,after,before-pool50`

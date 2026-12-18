# 대기열 등록 비교

환경 {'UTC': '2026-12-15T17:50:03.737789+00:00', 'kernel': '6.18.58.1-microsoft-standard-WSL2', 'cpu': 8, 'docker': '29.3.1', 'memory': 'MemTotal:       16123548 kB', 'k6': 'k6 v2.0.0 (commit/8c3be52cc1, go1.26.3, linux/amd64)', 'java': 'openjdk version "25.0.5.1" 2026-11-17'}
원시 출력 raw/phase6/compare-20261215T175003Z-7y2ncz4n

queue.js 전체 흐름 · 1000/100 · 0/10/30초에 1000/500/500명 · Phase 6 공통 시드와 예열 · WorkerTimer · Tomcat 200/100 · JVM -Xms1g -Xmx1g -XX:ActiveProcessorCount=8 · Hikari 1초 간격

변형 | git ref | SHA256 | Hikari max/min
---|---|---|---
before | e45dce0394bb54a0bf6717914ffcf0d7e532b692 | 0790b503da7877a912dfc746ce63e185935be3bb6c4fb1c5ce7671718472427c | 10/10
after1 | e45dce0394bb54a0bf6717914ffcf0d7e532b692 + 작업 트리(개선 1 보관 jar) | 8007e186f18364d8f21d2f912626af1a5ec93ce0649a16bfd7c369b7f661e5cd | 10/10
after2 | e45dce0394bb54a0bf6717914ffcf0d7e532b692 + 작업 트리(개선 2) | 8d28c4cc45a332c970108f44f44ee3ae4b3201058b71ec0a68ebd95d1e013941 | 10/10

지연 단위는 ms. 첫 파도는 최초 register 시작부터 5초 미만이며 시작은 완료 시각에서 duration과 blocked를 뺀 값이다.

순번 | 회차 | 변형 | register p95 | register p99 | 첫 파도 p95 | status p95 | enter p95 | seat p95 | purchase p95 | 5xx | 비409 오류 | active 최대 | pending 최대 | 첫 파도 건수 | 유효 | audit
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
1 | 1 | before | 2608.40 | 3260.13 | 2951.72 | 703.08 | 88.61 | 53.27 | 68.95 | 0.00 | 0.00 | 10.00 | 179.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
2 | 1 | after1 | 1537.74 | 2191.50 | 1790.59 | 481.62 | 144.45 | 37.43 | 54.42 | 0.00 | 0.00 | 10.00 | 133.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
3 | 1 | after2 | 680.57 | 773.70 | 738.25 | 268.54 | 34.87 | 36.31 | 51.76 | 0.00 | 0.00 | 4.00 | 0.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
4 | 2 | after1 | 1590.23 | 1826.26 | 1721.52 | 403.11 | 129.96 | 36.26 | 52.64 | 0.00 | 0.00 | 10.00 | 153.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
5 | 2 | after2 | 671.59 | 835.62 | 730.15 | 235.00 | 35.25 | 38.46 | 57.06 | 0.00 | 0.00 | 7.00 | 0.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
6 | 2 | before | 2609.29 | 3181.87 | 2926.34 | 695.98 | 398.80 | 44.68 | 53.96 | 0.00 | 0.00 | 10.00 | 160.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
7 | 3 | after2 | 531.57 | 742.85 | 636.37 | 281.15 | 32.41 | 36.92 | 54.99 | 0.00 | 0.00 | 5.00 | 0.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
8 | 3 | before | 2455.65 | 3167.42 | 2826.26 | 658.69 | 625.54 | 52.93 | 58.56 | 0.00 | 0.00 | 10.00 | 152.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}
9 | 3 | after1 | 1644.29 | 2131.39 | 1825.73 | 387.02 | 280.62 | 42.85 | 53.03 | 0.00 | 0.00 | 10.00 | 155.00 | 1000 | True | {"duplicate": 0, "sold_mismatch": 0, "over_limit": 0, "partial_bundle": 0, "response_db_mismatch": 0, "tickets": 2000, "db_success": 2000}

회차 요약 및 before 대비 변화율 (%) · (변형 / before − 1) × 100 · 기준값 0 또는 유효 회차 부족 시 —

통계 | 변형 | register p95 | register p99 | 첫 파도 p95 | status p95 | enter p95 | seat p95 | purchase p95 | 5xx | 비409 오류 | active 최대 | pending 최대
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
평균 | before | 2557.78 | 3203.14 | 2901.44 | 685.92 | 370.98 | 50.29 | 60.49 | 0.00 | 0.00 | 10.00 | 163.67
평균 | after1 | 1590.75 | 2049.72 | 1779.28 | 423.92 | 185.01 | 38.85 | 53.36 | 0.00 | 0.00 | 10.00 | 147.00
평균 | after2 | 627.91 | 784.06 | 701.59 | 261.56 | 34.18 | 37.23 | 54.60 | 0.00 | 0.00 | 5.33 | 0.00
평균 변화율 (%) | after1 | -37.81 | -36.01 | -38.68 | -38.20 | -50.13 | -22.76 | -11.79 | — | — | 0.00 | -10.18
평균 변화율 (%) | after2 | -75.45 | -75.52 | -75.82 | -61.87 | -90.79 | -25.97 | -9.73 | — | — | -46.67 | -100.00
중앙값 | before | 2608.40 | 3181.87 | 2926.34 | 695.98 | 398.80 | 52.93 | 58.56 | 0.00 | 0.00 | 10.00 | 160.00
중앙값 | after1 | 1590.23 | 2131.39 | 1790.59 | 403.11 | 144.45 | 37.43 | 53.03 | 0.00 | 0.00 | 10.00 | 153.00
중앙값 | after2 | 671.59 | 773.70 | 730.15 | 268.54 | 34.87 | 36.92 | 54.99 | 0.00 | 0.00 | 5.00 | 0.00
중앙값 변화율 (%) | after1 | -39.03 | -33.01 | -38.81 | -42.08 | -63.78 | -29.29 | -9.46 | — | — | 0.00 | -4.37
중앙값 변화율 (%) | after2 | -74.25 | -75.68 | -75.05 | -61.42 | -91.26 | -30.25 | -6.10 | — | — | -50.00 | -100.00

저장소 루트에서 재현

`backend/loadtest/queue/run-register-compare.sh --repeats 3 --order before,after1,after2`

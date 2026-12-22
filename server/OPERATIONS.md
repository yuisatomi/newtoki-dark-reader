# 뷰어 운영 설정

- 서버형 앱은 source 브랜치에서 배포한다. 운영 코드와 SQLite DB를 먼저 백업하고 작업자가 실행 중인 수집·번역을 마칠 때까지 기다린다.
- reader-browser.service는 /etc/systemd/system에 설치한다. 메모리 상한은 1400MiB, 디스크 캐시 상한은 100MiB다. 기존 cache.conf의 ExecStart 중복 지정은 백업 후 제거한다.
- reader-size.conf는 /etc/systemd/journald.conf.d에 설치한다. 전체 영구 저널 한도는 50MiB다.
- reader_cleanup.py는 /usr/local/sbin에 root 소유 0755로 설치하고 reader-cleanup.service 및 reader-cleanup.timer는 /etc/systemd/system에 설치한다. systemctl daemon-reload 후 systemctl enable --now reader-cleanup.timer로 활성화한다.
- 매일 한국시간 04시 30분에 백업 및 브라우저 구성요소를 정리한다. root로 python3 -I /usr/local/sbin/reader_cleanup.py 실행 시 후보만 확인하며 --apply 옵션이 있을 때만 정리한다. 최종 성공 기록은 /var/lib/reader-maintenance/latest.json에 저장한다.
- 자동 배포 백업은 root 전용 /var/backups/reader-auto/deploy-YYYYMMDDHHMMSS-커밋해시 형식으로 만든다. UTC 시각과 소문자 16진수 7~40자 해시를 쓴다. 검증 후 .complete 파일을 만든다. 최신 3개 및 24시간 이내 백업을 유지한다. .keep 파일이 있거나 .complete 파일이 없는 폴더는 정리와 개수 산정에서 제외한다.
- 수동 백업과 기존 /var/backups/reader-* 경로는 자동 정리하지 않는다. 롤백 시 기존 코드와 설정만 복원하고 운영 DB는 덮어쓰지 않는다.
- Chromium의 CertificateRevocation과 WasmTtsEngine은 서비스 사용자 권한으로 최신 3개와 최근 7일 버전을 보존한다. 쿠키 및 계정 디렉터리는 정리 대상에 포함하지 않는다.
- 관리 화면에서 디스크 사용률은 예약 공간을 제외해 계산한다. 사용률이 80% 이상이면 경고가 표시된다.

# KJK-KPT 한글패치 목록

`https://kjk-l10n-ko.github.io` 자동 생성 저장소입니다.

- `build.py`가 `kjk-l10n-ko` org의 공개 `*-l10n-ko` 저장소와 최신 릴리즈, Steam 공식 2:3 커버를 읽어 정적 페이지를 생성합니다.
- `https://kjk-l10n-ko.github.io/<steam_appid>`로 접속하면 해당 게임의 최신 GitHub 릴리즈로 자동 이동합니다.
- 특정 게임의 이동 링크를 수동으로 바꾸려면 `overrides.json`에 `"<steam_appid>": "https://..."`를 추가해 푸시합니다.
- 매일 UTC 00:00 `cron`과 `repository_dispatch` (`patch-released`)로 자동 갱신됩니다.

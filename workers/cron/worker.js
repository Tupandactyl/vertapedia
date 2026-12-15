// 30분마다 GitHub 의 "시트 반영과 배포"를 깨워 편집진 시트를 확인하게 한다(GitHub 예약 실행은 자주 건너뛴다).
// check_sheets=true 라서 시트가 바뀌었고 45분이 지났을 때만 배포한다.
// 공개 주소는 없다. GH_TOKEN 은 이 저장소의 Actions 쓰기 권한만 있는 토큰이다.
export default {
  async scheduled(event, env) {
    const r = await fetch(`https://api.github.com/repos/${env.REPO}/actions/workflows/build.yml/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "sheet-check-cron",
      },
      body: JSON.stringify({ ref: "main", inputs: { check_sheets: "true" } }),
    });
    if (!r.ok) throw new Error(`GitHub ${r.status}`);
  },
};

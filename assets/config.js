/*
 * 여권검산 런타임 설정.
 *
 * proxyBase:
 *   ""            → 번들 스냅샷(GenRank.com 2026-52주, 2026-12-25 확인)만 사용합니다. 추가 요청 없음.
 *   "/api/genrank" → 서버리스 프록시(Netlify Function 등)를 통해 GenRank.com API v2를 실시간으로 읽습니다.
 *                    (API 키는 서버 환경변수 GENRANK_API_KEY에만 두고 브라우저로 보내지 않습니다.)
 *
 * 배포 안내는 README.md의 "실시간 API 연결"을 보세요.
 */
window.GENRANK_CONFIG = {
  proxyBase: "/api/genrank"
};

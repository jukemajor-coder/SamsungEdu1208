"""[범위] 검사 — 테스트를 고정한 뒤(베이스라인 태그) 무엇이 바뀌었는지 git으로 확인한다.

테스트가 통과했다는 사실만으로는 「약속한 대로 고쳤다」를 알 수 없다. 그래서 두 가지를 따로 본다.

    1. 바뀐 앱 파일이 검증 기준 「문제 기록」의 「바꿀 파일」(사람이 승인한 범위) 안에만 있는가
    2. 테스트 · 검증 기준 · 검증 도구가 베이스라인 그대로인가(테스트를 고쳐서 통과시키지 않았는가)

베이스라인 태그는 3단계 끝에 참여자가 다는 git 태그다: 경로 A는 baseline-N, 경로 B는 oss-N(--base로 준다).
"""

import re
import subprocess

from harness import APP
from harness.core import contract

# 베이스라인 뒤 바뀌면 안 되는 곳. 측정 기록(harness/results)은 .gitignore라 git에 보이지 않는다.
LOCKED = ("catalog/tests/", "reservations/tests/", "harness/")
# 참여자의 메모 · 프롬프트 · 하네스 설정. 언제든 바뀌어도 된다(보지 않는다).
OWN = ("notes/", "prompts/", ".claude/")


def git_lines(*args):
    """git 명령의 (종료 코드, 비어 있지 않은 출력 줄 목록)."""
    r = subprocess.run(["git", *args], cwd=APP, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, [line.strip() for line in r.stdout.splitlines() if line.strip()]


def only_record_changed(tag, rel):
    """검증 기준 파일에서 「문제 기록」 절만 바뀌었으면 True.

    「문제 기록」(재현 · 원인 분석 추천안)은 베이스라인 뒤에도 고쳐 적는 메모라 허용하고,
    「## 지킬 기능」부터 아래(테스트의 기준)는 그대로여야 한다.
    """
    if not re.fullmatch(r"harness/CONTRACT-\d\.md", rel):
        return False
    r = subprocess.run(["git", "show", f"{tag}:./{rel}"], cwd=APP, capture_output=True, text=True, encoding="utf-8")
    now = APP / rel
    if r.returncode or not now.exists():
        return False

    def locked_part(text):
        return text.replace("\r\n", "\n").split("## 지킬 기능", 1)[-1]

    return locked_part(r.stdout) == locked_part(now.read_text(encoding="utf-8"))


def next_baseline_parent(problem, tag):
    """다음 문제의 베이스라인 태그가 있고 작업 트리가 깨끗하면, 그 태그 직전 커밋을 돌려준다(없으면 None).

    문제 N의 [범위]는 baseline-N부터 문제 N 수정까지만 봐야 한다. 문제 N+1 작업이 이미 커밋돼 있어도
    그 변경이 문제 N의 범위 밖으로 잡히지 않게 한다. 커밋하지 않은 변경이 있으면 지금 하는 수정이므로 HEAD 기준으로 본다.
    """
    m = re.fullmatch(r"(.*?)(\d+)", tag)
    if not m or int(m.group(2)) != problem:
        return None
    nxt = f"{m.group(1)}{problem + 1}"
    if git_lines("rev-parse", "--verify", "--quiet", nxt)[0] != 0:
        return None
    if git_lines("merge-base", "--is-ancestor", tag, nxt)[0] != 0 or git_lines("merge-base", "--is-ancestor", nxt, "HEAD")[0] != 0:
        return None
    if git_lines("status", "--porcelain", "--untracked-files=no")[1]:
        return None
    code, parent = git_lines("rev-parse", "--verify", "--quiet", f"{nxt}^")
    return parent[0] if code == 0 and parent else None


def check(problem, base=None):
    """[범위] 한 줄을 출력한다. 범위를 어겼거나 확인할 수 없으면 False."""
    tag = base or f"baseline-{problem}"
    # 경로 B(오픈 소스 스킬)는 oss-N 태그를 쓴다 — 문제 2 · 3에만 있는 길이다
    path_b_hint = (f" 경로 B(설치한 오픈 소스 스킬로 푸는 길)면 이 명령에 --base oss-{problem} 옵션을 붙여 다시 실행합니다. 경로 A면"
                   if not base and problem != 1 else "")

    code, _ = git_lines("rev-parse", "--verify", "--quiet", tag)
    if code != 0:
        print(f"[범위] {tag} 태그가 없어 확인하지 않았습니다.{path_b_hint} 3단계 끝에 테스트와 검증 기준을 커밋한 그 커밋(고친 코드는 들어 있지 않다)에 "
              f"명령 창에서 git tag {tag} 로 태그를 달고 이 명령을 다시 실행합니다. 고친 코드까지 이미 커밋했으면 git log --oneline 으로 그 커밋을 찾아 git tag {tag} <커밋> 으로 답니다.")
        return True  # 태그를 아직 달지 않은 것은 실패가 아니다(안내만 한다)

    code, _ = git_lines("merge-base", "--is-ancestor", tag, "HEAD")
    if code != 0:  # 다른 브랜치의 태그와 비교하면 엉뚱한 파일이 모두 범위 밖으로 나온다
        print(f"[범위] 확인 못 함 — {tag} 태그가 지금 브랜치의 조상이 아니다. 이 브랜치의 베이스라인 태그를 --base <태그>로 붙여 다시 실행한다(예: 경로 B는 --base oss-{problem}).")
        return False

    allowed = contract.allowed_files(problem)
    end = next_baseline_parent(problem, tag)
    if end:  # 뒤 문제의 베이스라인이 이미 있으면, 이 문제의 변경은 그 직전까지만 본다
        _, changed = git_lines("diff", "--name-only", "--relative", tag, end, "--", ".")
        added = []
    else:
        _, changed = git_lines("diff", "--name-only", "--relative", tag, "--", ".")
        _, added = git_lines("ls-files", "--others", "--exclude-standard")  # 아직 커밋하지 않은 새 파일
    files = sorted(set(changed) | set(added))
    locked = [f for f in files if f.startswith(LOCKED) and not only_record_changed(tag, f)]
    app_files = [f for f in files if not f.startswith(LOCKED + OWN)]
    outside = [f for f in app_files if f not in allowed]
    inside = [f for f in app_files if f in allowed]

    if not allowed:
        print(f"[범위] 확인 못 함 — harness/CONTRACT-{problem}.md 「문제 기록」의 「바꿀 파일」이 비어 있다. "
              f"바뀐 앱 파일 {len(app_files)}개: {' · '.join(app_files) or '없음'}")
        return False

    parts = [f"바꿀 파일 {len(allowed)}개 중 {len(inside)}개 바뀜",
             f"범위 밖 {len(outside)}개" + (f"({' · '.join(outside)})" if outside else ""),
             "테스트와 검증 도구 그대로" if not locked else f"테스트와 검증 도구 바뀜 {len(locked)}개({' · '.join(locked)})"]
    ok = not outside and not locked
    print(f"[범위] {'통과' if ok else '실패'} — {tag} 뒤 " + " · ".join(parts))
    return ok

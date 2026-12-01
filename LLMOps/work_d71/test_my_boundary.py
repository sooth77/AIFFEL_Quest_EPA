import copy
import pytest
from lesson_data import example_pair,DEFAULT_RULES
from release_policy import evaluate_gate

# 잡으려는 버그: 가중치 비율 비교를 '<'로 잘못 써서 기준값과 정확히 같은 후보를 막는 경우,
# 그리고 누락·0 값을 그대로 나눠 비율 0.0으로 '통과'시키는 경우.
# 원본 가중치는 10.0GiB이고 기준은 0.45이므로 4.5GiB가 정확한 경계입니다.
@pytest.mark.parametrize('candidate_gib,expected',[
    (4.5,True),           # 비율 0.45 = 기준 → '이하'이므로 통과
    (4.51,False),         # 비율 0.451 → 기준을 조금 넘으면 차단
    (0.0,False),          # 0GiB는 측정 실패를 0으로 채운 값 → 비율 0이어도 차단
    (-4.0,False),         # 음수 크기는 잘못된 입력
    (float('nan'),False), # NaN은 어떤 비교도 False라 통과로 새기 쉬움
])
def test_my_boundary(candidate_gib,expected):
    base,candidate=example_pair()
    candidate=copy.deepcopy(candidate)
    candidate['startup']['weights_gib']=candidate_gib
    r=evaluate_gate(base,candidate,DEFAULT_RULES)
    assert r['ok'] is expected
    if not expected:
        assert any('가중치' in reason for reason in r['reasons'])

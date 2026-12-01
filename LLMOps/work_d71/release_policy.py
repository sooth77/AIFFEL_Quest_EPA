from lesson_io import finite_number
from result_checks import compare_results

RULE_KEYS=['max_correct_drop','max_flips','max_weight_ratio','max_cjk','slo_ttft','slo_itl']

def _get(data,*keys):
    """중첩 값을 꺼냅니다. 없으면 None. 기본값 0으로 채우지 않습니다."""
    for key in keys:
        if not isinstance(data,dict) or key not in data:return None
        data=data[key]
    return data

def evaluate_gate(base,candidate,rules):
    """통과하면 {'ok': True, 'reasons': []}, 실패하면 이유 목록을 반환합니다.

    비교 불가, 요청 실패/누락, 정답 감소, flip, 가중치/언어/응답 시간 기준을 검사합니다.
    빠진 측정값을 0으로 바꾸지 않습니다. 이번 단계는 파일을 변경하지 않습니다.
    """
    # 0) 기준 자체가 잘못되면 판정하지 않음 (기준 누락을 '무제한'으로 해석하지 않기)
    bad_rules=[k for k in RULE_KEYS if not finite_number(rules.get(k)) or rules[k]<0]
    if bad_rules:
        return {'ok':False,'reasons':[f'기준 오류(누락·음수·숫자 아님): {bad_rules}']}

    # 1) 비교 가능성: 불가능하면 Step 1의 이유를 그대로 반환
    cmp=compare_results(base,candidate)
    if not cmp['comparable']:
        return {'ok':False,'reasons':['비교 불가: '+r for r in cmp['reasons']]}

    reasons=[]
    # 2) 요청 실패: 양쪽 모두 기록이 있고 0이어야 함
    for side,data in [('원본',base),('후보',candidate)]:
        v=data.get('요청 실패')
        if not finite_number(v):reasons.append(f'{side} 요청 실패 기록 누락 또는 잘못된 값: {v!r}')
        elif v!=0:reasons.append(f'{side} 요청 실패 {v}건')

    # 3) 정답 감소와 맞음→틀림 (총수가 같아도 flip은 따로 검사)
    drop=cmp['base_correct']-cmp['candidate_correct']
    if drop>rules['max_correct_drop']:
        reasons.append(f"정답 수 감소 {drop}개 ({cmp['base_correct']}→{cmp['candidate_correct']}), 허용 {rules['max_correct_drop']}")
    if len(cmp['flips'])>rules['max_flips']:
        reasons.append(f"맞음→틀림 {len(cmp['flips'])}개 {cmp['flips']}, 허용 {rules['max_flips']} "
                       f"(틀림→맞음 {cmp['fixes']}가 있어 총수는 같을 수 있음)")

    # 4) 가중치 비율: 양쪽 모두 양의 유한수여야 계산
    bw,cw=_get(base,'startup','weights_gib'),_get(candidate,'startup','weights_gib')
    if not (finite_number(bw) and bw>0):reasons.append(f'원본 가중치 크기 누락·비정상: {bw!r}')
    if not (finite_number(cw) and cw>0):reasons.append(f'후보 가중치 크기 누락·비정상: {cw!r}')
    if finite_number(bw) and bw>0 and finite_number(cw) and cw>0 and cw/bw>rules['max_weight_ratio']:
        reasons.append(f"가중치 비율 {cw/bw:.3f} > {rules['max_weight_ratio']}")

    # 5) 한자 섞인 답 비율: 0~1 범위의 수
    cjk=_get(candidate,'output','한자 섞인 답 비율')
    if not (finite_number(cjk) and 0<=cjk<=1):reasons.append(f'한자 섞인 답 비율 누락·범위 밖: {cjk!r}')
    elif cjk>rules['max_cjk']:reasons.append(f"한자 섞인 답 비율 {cjk} > {rules['max_cjk']}")

    # 6) 응답 시간: 실패 0이고 두 SLO를 만족하는 운용 조건(동시 수)이 하나 이상
    curve=candidate.get('curve')
    usable,notes=[],[]
    if not isinstance(curve,list) or not curve:
        reasons.append('응답 시간 곡선(curve) 누락')
    else:
        for point in curve:
            level=_get(point,'동시');fail=_get(point,'실패')
            ttft=_get(point,'ttft_p99');gap=_get(point,'chunk_gap_p99')
            if not all(finite_number(v) and v>=0 for v in [fail,ttft,gap]):
                notes.append(f'동시 {level!r}: 측정값 누락·비정상');continue
            if fail==0 and ttft<=rules['slo_ttft'] and gap<=rules['slo_itl']:usable.append(level)
            else:notes.append(f'동시 {level}: 실패 {fail}, ttft_p99 {ttft}s, chunk_gap_p99 {gap}s')
        if not usable:
            reasons.append(f"SLO(ttft≤{rules['slo_ttft']}s, gap≤{rules['slo_itl']}s, 실패 0)를 만족하는 운용 조건 없음: {notes}")

    return {'ok':not reasons,'reasons':reasons,
            'detail':{'correct':[cmp['base_correct'],cmp['candidate_correct']],
                      'flips':cmp['flips'],'fixes':cmp['fixes'],'usable_levels':usable}}

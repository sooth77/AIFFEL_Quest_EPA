from lesson_io import read,pair_paths

REQUIRED_CONDITIONS=['mode','question_hash','questions','levels','output_tokens']
MODEL_SPECIFIC=['fp']  # 모델마다 다른 식별값이라 비교에서 제외

def compare_results(base,candidate):
    """조건·문항을 검증한 뒤 정답 수와 맞음→틀림 문항을 반환합니다.

    반환 키: comparable, reasons, base_correct, candidate_correct, flips
    (추가) fixes: 틀림→맞음 문항. 정답 총수가 같아도 문항이 바뀐 것을 설명하는 근거입니다.
    비교할 수 없으면 두 정답 수와 flips·fixes는 None으로 반환합니다.
    """
    reasons=[]
    sides={'원본':base,'후보':candidate}

    # 1) 측정 조건: 필수 항목 존재 → fp를 뺀 모든 항목이 같은지
    conds={}
    for side,data in sides.items():
        c=data.get('conditions') if isinstance(data,dict) else None
        if not isinstance(c,dict):
            reasons.append(f'{side} conditions 없음 또는 사전이 아님');c={}
        conds[side]=c
        for key in REQUIRED_CONDITIONS:
            if key not in c:reasons.append(f'{side} conditions.{key} 누락')
    for key in sorted(set(conds['원본'])|set(conds['후보'])):
        if key in MODEL_SPECIFIC:continue
        if key in conds['원본'] and key in conds['후보']:
            if conds['원본'][key]!=conds['후보'][key]:
                reasons.append(f"조건 다름 {key}: 원본={conds['원본'][key]!r}, 후보={conds['후보'][key]!r}")
        elif key not in REQUIRED_CONDITIONS:  # 필수 항목 누락은 위에서 이미 기록
            reasons.append(f'조건 {key}가 한쪽에만 있음')

    # 2) 문항별 정오: 비어 있지 않은 bool 사전, 같은 문항 ID, 선언한 문항 수와 일치
    answers={}
    for side,data in sides.items():
        a=data.get('correct') if isinstance(data,dict) else None
        if not isinstance(a,dict) or not a:
            reasons.append(f'{side} correct가 비어 있거나 사전이 아님');a={}
        bad=[q for q,v in a.items() if type(v) is not bool]  # 'False' 문자열·0/1 거부
        if bad:reasons.append(f'{side} correct 값이 bool이 아님: {bad}')
        n=conds[side].get('questions')
        if a and isinstance(n,int) and len(a)!=n:
            reasons.append(f'{side} 문항 수 {len(a)}개가 conditions.questions={n}과 다름')
        answers[side]=a
    only_base=sorted(set(answers['원본'])-set(answers['후보']))
    only_cand=sorted(set(answers['후보'])-set(answers['원본']))
    if only_base:reasons.append(f'후보에 없는 문항: {only_base}')
    if only_cand:reasons.append(f'원본에 없는 문항: {only_cand}')

    if reasons:  # 교집합만 남겨 계산하지 않고 비교 자체를 거부
        return {'comparable':False,'reasons':reasons,'base_correct':None,
                'candidate_correct':None,'flips':None,'fixes':None}

    b,c=answers['원본'],answers['후보']
    return {'comparable':True,'reasons':[],
            'base_correct':sum(b.values()),'candidate_correct':sum(c.values()),
            'flips':[q for q in b if b[q] and not c[q]],
            'fixes':[q for q in b if not b[q] and c[q]]}

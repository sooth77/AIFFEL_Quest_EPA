import time
from pathlib import Path
from lesson_io import read,write,sha,pair_paths
from release_policy import evaluate_gate

def release(pair_file,rules_file,root,approved=False,purpose='rehearsal'):
    base_file,candidate_file=pair_paths(pair_file)
    base,candidate=read(base_file),read(candidate_file)
    root=Path(root)
    # 작성 1: 게이트 판정을 먼저 계산하고 기록합니다. current.json은 아직 건드리지 않습니다.
    gate=evaluate_gate(base,candidate,read(rules_file))
    write(root/'gate.json',{'pair':str(pair_file),'candidate_sha256':sha(candidate_file),
                            'rules_sha256':sha(rules_file),'checked_at':time.time(),**gate})
    # 작성 2: 실패면 여기서 반환 → 아래 참조 갱신 코드에 도달하지 않음
    if not gate['ok']:
        return {'ok':False,'changed':False,'gate':gate}

    # 게이트 통과와 출시 승인은 다른 조건입니다.
    if not approved:
        raise PermissionError('게이트는 통과했지만 승인(approved=True)이 없어 참조를 바꾸지 않습니다.')
    if purpose not in ['rehearsal','measured']:
        raise ValueError('purpose는 rehearsal 또는 measured입니다.')
    # measured는 양쪽 conditions.mode가 gpu인 자료만 허용합니다.
    if purpose=='measured':
        modes=[base['conditions'].get('mode'),candidate['conditions'].get('mode')]
        if modes!=['gpu','gpu']:
            raise ValueError(f'measured 출시는 실측(gpu) 자료만 허용합니다. 현재 mode={modes}')

    record={'release_id':purpose+'-'+sha(candidate_file)[:12]+'-'+sha(rules_file)[:8],
            'purpose':purpose,'candidate_model':candidate['model'],
            'candidate_sha256':sha(candidate_file),'baseline_sha256':sha(base_file),
            'rules_sha256':sha(rules_file),'source_mode':candidate['conditions']['mode'],
            'created_at':time.time()}
    current=root/'current.json';previous=root/'previous.json'
    # 작성 3: 같은 후보·같은 기준(release_id 동일)이 이미 current면 아무것도 바꾸지 않음
    if current.exists():
        existing=read(current)
        if existing.get('release_id')==record['release_id']:
            return {'ok':True,'changed':False,'release':existing}
    # 작성 4: 출시 기록 보관 → 기존 current를 previous로 → 새 current 저장 (모두 원자적 쓰기)
    history=root/'releases'/f"{record['release_id']}.json"
    if not history.exists():write(history,record)
    if current.exists():write(previous,read(current))
    write(current,record)
    return {'ok':True,'changed':True,'release':record}

def rollback(root):
    """previous.json을 current.json으로 복원하고 복원한 기록을 반환합니다.
    previous가 없으면 FileNotFoundError를 발생시킵니다. previous는 유지합니다.
    """
    root=Path(root);previous=root/'previous.json';current=root/'current.json'
    if not previous.exists():
        raise FileNotFoundError(f'{previous}가 없어 복구할 직전 참조가 없습니다.')
    record=read(previous)
    replaced=read(current) if current.exists() else None
    write(current,record)  # previous는 지우지 않음 → 같은 복구를 다시 해도 결과가 같음
    write(root/'rollback.json',{'restored':record.get('release_id'),
          'replaced':replaced.get('release_id') if replaced else None,'at':time.time()})
    return record

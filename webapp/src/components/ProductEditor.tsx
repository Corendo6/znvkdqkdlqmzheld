import React, { useState } from 'react';
import { Form, show, labels, type Field, type Row } from '../shared';
import { Button } from '../button';
export function ProductEditor({ fields, initial, onSave, onCancel }: {
    fields: Field[];
    initial: Row;
    onSave: (v: Row) => Promise<void>;
    onCancel: () => void;
}) {
    const [editing, setEditing] = useState(initial), [draft, setDraft] = useState<Row | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
    const changes = draft ? fields.filter(([key]) => String(draft[key] ?? '') !== String(initial[key] ?? '')) : [];
    if (draft)
        return <div className="change-review"><h2>저장 전 변경 내용 확인</h2><p className="hint">이 PC의 관리 데이터만 수정합니다. 쿠팡 상품 가격은 변경하지 않습니다.</p><table><thead><tr><th>항목</th><th>변경 전</th><th>변경 후</th></tr></thead><tbody>{changes.map(([key, name]) => <tr key={key}><th>{name}</th><td>{show(initial[key])}</td><td><strong>{show(draft[key])}</strong></td></tr>)}</tbody></table>{!changes.length && <p className="hint">변경한 값이 없습니다.</p>}{error && <p className="error" role="alert">{error}</p>}<div className="actionbar"><Button disabled={busy || !changes.length} onClick={async () => { setBusy(true); setError(''); try {
            await onSave(draft);
        }
        catch (e) {
            setError((e as Error).message);
        }
        finally {
            setBusy(false);
        } }}>{busy ? '저장 중…' : '변경 확인 · 저장'}</Button><Button variant="outline" disabled={busy} onClick={() => setDraft(null)}>다시 수정</Button><Button variant="outline" disabled={busy} onClick={onCancel}>취소</Button></div></div>;
    return <><p className="hint">모델·사은품·메모·수동 지도가·쿠폰가를 수정할 수 있습니다. 저장 전 변경 내용을 확인합니다.</p><Form fields={fields} initial={editing} label="변경 내용 확인" onSubmit={async (v) => { setEditing(v); setDraft(v); }}/><Button variant="outline" onClick={onCancel}>수정 취소</Button></>;
}

import React, { useEffect, useMemo, useState } from 'react';
import { Package, ArrowUpRight, Download, Plus } from 'lucide-react';
import { Button } from '../button';
import { api, json, download, DataTable, Form, Details, ProductImage, labels, show, type Row, type Field } from '../shared';
import { type UI, useData, Loading, Tabs, Columns, exportTable, copyRows, remove, dayAgo, productKeys, inventoryKeys, marginKeys } from '../pageSupport';
import { usePreference } from '../preferences';
import { matches } from '../tableLogic';
export function SettingsPage({ ui }: {
    ui: UI;
}) {
    const { data, error } = useData('settings', ui.revision);
    if (!data)
        return <Loading error={error}/>;
    return <div className="settings-grid"><article className="settings-panel"><h2>쿠팡 API 연결</h2><p className="hint">저장된 키: Access {data.access_key_saved ? '있음' : '없음'} · Secret {data.secret_key_saved ? '있음' : '없음'}<br />키 입력란을 비우면 기존 키가 유지됩니다.</p><Form fields={[['api_vendor_id', '판매자 번호'], ['access_key', 'Access Key', 'password'], ['secret_key', 'Secret Key', 'password']]} initial={{ api_vendor_id: data.api_vendor_id }} onSubmit={v => ui.run(() => json('settings', v), 'API 설정을 저장했습니다.')}/></article><article className="settings-panel"><h2>표시 · 재고 · 수수료</h2><DisplaySettings data={data} ui={ui}/></article><article className="settings-panel wide"><h2>API 조회 · 재시도</h2><p className="hint">기존 호출 간격과 429 재시도 처리를 사용합니다. 완료된 날짜는 저장되며 중단 후 다시 이어서 조회할 수 있습니다.</p><SyncForm ui={ui}/></article><article className="settings-panel wide"><h2>파일 가져오기</h2><ImportForm ui={ui}/></article><article className="settings-panel wide"><h2>백업 · 로그</h2><div className="actionbar"><Button variant="outline" onClick={() => ui.run(() => json('local/data', {}))}>DB 폴더 열기</Button><Button variant="outline" onClick={() => ui.run(() => json('local/logs', {}))}>로그 폴더 열기</Button><Button variant="outline" onClick={() => ui.run(() => json('local/today', {}))}>오늘 로그 열기</Button></div><p className="hint">기존 SQLite 파일을 그대로 사용합니다. 가져오기와 삭제 전에는 자동 백업합니다.</p><div className="actionbar"><Button onClick={() => ui.run(() => download('backup', 'coupang_manager_backup.db', {}), '백업 파일을 저장했습니다.')}>DB 백업 다운로드</Button><Button variant="outline" onClick={() => ui.run(async () => { const v = await json('logs'); ui.window('실행 로그', <><Button variant="outline" onClick={() => ui.run(() => navigator.clipboard.writeText(v.text), '로그를 복사했습니다.')}>로그 복사</Button><pre className="log-text">{v.text}</pre></>); })}>최근 로그 보기</Button><Button variant="outline" onClick={() => ui.form('프로그램 종료', [['confirmation', '종료하려면 “종료” 입력']], {}, async (v) => {
            if (v.confirmation !== '종료')
                throw new Error('종료를 입력하세요.');
            await json('shutdown', {});
            location.reload();
        })}>서버 종료</Button></div></article><article className="settings-panel wide"><h2>원본 데이터로 초기화</h2><p className="hint">현재 수정 내용을 원본 초기 DB로 되돌립니다. 실행 전에 현재 DB를 자동 백업합니다.</p><Button variant="outline" onClick={() => ui.form('원본 데이터로 초기화', [['confirmation', '초기화하려면 “초기화”를 입력하세요']], {}, v => json('reset', v))}>원본 데이터로 초기화</Button></article></div>;
}
function DisplaySettings({ data, ui }: {
    data: Row;
    ui: UI;
}) { const [multitap, setMultitap] = useState(data.display_multitap_only === '1'), [hide, setHide] = useState(data.product_hide_rocket === '1'); return <><label className="check"><input type="checkbox" checked={multitap} onChange={e => setMultitap(e.target.checked)}/>멀티탭 관련 상품만 표시 (재고·마진에도 적용)</label><label className="check"><input type="checkbox" checked={hide} onChange={e => setHide(e.target.checked)}/>상품 관리에서 로켓그로스 숨김</label><Form fields={[['commission_rate', '수수료(%)', 'number'], ['rg_lead_days', '입고 소요일', 'number'], ['rg_target_days', '목표 재고일', 'number'], ['rg_safety_days', '안전 재고일', 'number']]} initial={{ commission_rate: data.commission_rate || 7.8, rg_lead_days: data.rg_lead_days || 5, rg_target_days: data.rg_target_days || 14, rg_safety_days: data.rg_safety_days || 3 }} onSubmit={async (v) => { await json('settings', { ...v, display_multitap_only: multitap ? '1' : '0', product_hide_rocket: hide ? '1' : '0' }); ui.refresh(); }}/></>; }
function SyncForm({ ui }: {
    ui: UI;
}) { const [force, setForce] = useState(false), [days, setDays] = useState(30); return <><div className="actionbar">{[1, 7, 30].map(n => <Button key={n} variant="outline" onClick={() => setDays(n)}>{n === 1 ? '전일' : `최근 ${n}일`}</Button>)}<span>결제일 기준 · 한 번에 최대 30일</span></div><label className="check"><input type="checkbox" checked={force} onChange={e => setForce(e.target.checked)}/>완료 날짜도 다시 수집</label><Form key={days} fields={[['scope', '조회 범위', 'combo', ['전체', '상품 · 판매상태 · 노출 ID', '로켓그로스 재고', '일일 주문 매출', '연결 테스트']], ['start', '매출 시작일', 'date'], ['end', '매출 종료일', 'date']]} initial={{ scope: '전체', start: dayAgo(days), end: dayAgo(1) }} label="조회 시작" onSubmit={async (v) => { const scope = ({ '전체': 'all', '상품 · 판매상태 · 노출 ID': 'products', '로켓그로스 재고': 'inventory', '일일 주문 매출': 'orders', '연결 테스트': 'test' } as Row)[v.scope]; await json('jobs', { ...v, scope, force }); ui.refresh(); }}/><Button variant="outline" onClick={() => ui.run(() => json('jobs/cancel', {}), '조회 취소를 요청했습니다.')}>현재 조회 취소</Button></>; }
function ImportForm({ ui }: {
    ui: UI;
}) {
    const [kind, setKind] = useState('daily'), [sheets, setSheets] = useState(['등록관리', '그로스 입고 관리', '일일 매출']), [duplicates, setDuplicates] = useState(false), [day, setDay] = useState(dayAgo(1)), [year, setYear] = useState(dayAgo(0).slice(0, 4)), [file, setFile] = useState<File | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
    return <form onSubmit={async (e) => {
            e.preventDefault();
            if (!file) {
                setError('파일을 선택하세요.');
                return;
            }
            if (kind === 'workbook' && !sheets.length) {
                setError('가져올 시트를 선택하세요.');
                return;
            }
            setBusy(true);
            setError('');
            try {
                const result = await (await api('import/' + kind + '?' + new URLSearchParams({ filename: file.name, day, year, sheets: kind === 'workbook' ? sheets.join('|') : '', allow_duplicates: String(duplicates) }), undefined, file)).json();
                ui.window('가져오기 결과', <Details value={result}/>);
                ui.refresh();
            }
            catch (e) {
                setError((e as Error).message);
            }
            finally {
                setBusy(false);
            }
        }}><div className="form-grid"><label>자료 종류<select value={kind} onChange={e => setKind(e.target.value)}>{[['daily', '쿠팡 일일매출 Excel'], ['csv', '매출 CSV'], ['models', '모델 마스터 Excel'], ['workbook', '기존 관리 통합문서']].map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></label><label>파일<input type="file" accept={kind === 'csv' ? '.csv' : '.xlsx,.xlsm'} onChange={e => setFile(e.target.files?.[0] || null)}/></label>{kind === 'daily' && <label>매출 날짜<input type="date" value={day} onChange={e => setDay(e.target.value)}/></label>}{kind === 'workbook' && <label>연도 없는 입고일의 기준 연도<input type="number" value={year} onChange={e => setYear(e.target.value)}/></label>}</div>{error && <div className="error">{error}</div>}{kind === 'daily' && <label className="check"><input type="checkbox" checked={duplicates} onChange={e => setDuplicates(e.target.checked)}/>기존 합계 중복 가능성 확인 · 옵션 ID 없는 이전 매출이 있을 때만 필요</label>}{kind === 'workbook' && <div className="actionbar">{['등록관리', '그로스 입고 관리', '일일 매출'].map(n => <label key={n}><input type="checkbox" checked={sheets.includes(n)} onChange={e => setSheets(e.target.checked ? [...sheets, n] : sheets.filter(x => x !== n))}/>{n}</label>)}</div>}<p className="hint">통합문서는 등록관리 · 그로스 입고 관리 · 일일 매출 시트를 읽습니다. 기존 자료와 겹치는 경우 기존 프로그램의 병합 규칙을 적용합니다.</p><Button disabled={busy}>{busy ? '가져오는 중…' : '백업 후 가져오기'}</Button></form>;
}

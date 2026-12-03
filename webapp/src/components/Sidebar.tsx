import React from 'react';
import { LayoutDashboard, Package, Warehouse, Database, Calculator, ChartNoAxesCombined, Settings, ChevronDown } from 'lucide-react';
import { usePreference } from '../preferences';
export const menu = [
    { id: 'dashboard', label: '대시보드', Icon: LayoutDashboard },
    { id: 'products', label: '상품 관리', Icon: Package, children: [['products.overview', '상품 현황'], ['products.manage', '상품 관리'], ['products.models', '모델 마스터']] },
    { id: 'rocket', label: '로켓그로스', Icon: Warehouse, children: [['rocket.inventory', '현황'], ['rocket.inbound', '입고 관리'], ['rocket.history', '입고 이력']] },
    { id: 'sales', label: '매출 분석', Icon: ChartNoAxesCombined, children: [['sales.daily', '일일 매출'], ['sales.compare', '매출 비교']] },
    { id: 'margin', label: '마진 관리', Icon: Calculator, children: [['margin.growth', '그로스 마진']] },
    { id: 'settings', label: '데이터 · 설정', Icon: Settings }
];
export const pageNames = Object.fromEntries(menu.flatMap(g => g.children || [[g.id, g.label]]));
export function Sidebar({ page, onNavigate }: {
    page: string;
    onNavigate: (id: string) => void;
}) {
    const [expanded, setExpanded] = usePreference<Record<string, boolean>>('navigation:expanded', { products: true, rocket: true, sales: true, margin: true });
    React.useEffect(() => { const group = menu.find(g => g.children?.some(([id]) => id === page)); if (group)
        setExpanded(s => ({ ...s, [group.id]: true })); }, [page]);
    return <nav aria-label="업무 메뉴">{menu.map(g => <div className="nav-group" key={g.id}><button aria-expanded={g.children ? !!expanded[g.id] : undefined} className={page === g.id ? 'active' : ''} onClick={() => g.children ? setExpanded(s => ({ ...s, [g.id]: !s[g.id] })) : onNavigate(g.id)}><g.Icon size={17}/>{g.label}{g.children && <ChevronDown className={expanded[g.id] ? 'expanded' : ''} size={14}/>}</button>{g.children && expanded[g.id] && <div className="nav-children">{g.children.map(([id, name]) => <button key={id} aria-current={page === id ? 'page' : undefined} className={page === id ? 'active' : ''} onClick={() => onNavigate(id)}>{name}</button>)}</div>}</div>)}</nav>;
}

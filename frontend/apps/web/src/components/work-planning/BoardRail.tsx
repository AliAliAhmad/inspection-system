import React, { createContext, useContext } from 'react';
import { Tooltip } from 'antd';

/**
 * The tool rail (Ali, 2026-12-12: header option "B + C", "i feel that am using
 * many buttons"). A slim dark strip on the board's inline-start side. The tools
 * and alert lists that used to crowd the berth bar draw here as small icon
 * buttons with a count.
 *
 * The existing buttons KEEP their own modal and query. Inside <BoardRail> they
 * read `useRail()` and draw their trigger as a <RailButton> instead of a wide
 * button; outside it they are unchanged.
 */
const RailContext = createContext(false);
export const useRail = () => useContext(RailContext);

const TONE: Record<string, string> = { red: '#d92d20', amber: '#dc6803', grey: '#475467' };

type RailButtonProps = {
  icon: React.ReactNode;
  label: string;
  count?: number;
  tone?: 'red' | 'amber' | 'grey';
  onClick?: React.MouseEventHandler<HTMLButtonElement>;
  disabled?: boolean;
  danger?: boolean;
} & Omit<React.ButtonHTMLAttributes<HTMLButtonElement>, 'onClick' | 'disabled'>;

/** forwardRef + rest props: a Popconfirm / Popover around it (Clear) needs both. */
export const RailButton = React.forwardRef<HTMLButtonElement, RailButtonProps>((
  { icon, label, count, tone = 'red', onClick, disabled, danger, ...rest }, ref) => (
  <Tooltip title={label} placement="right">
    <button
      {...rest}
      ref={ref}
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={count ? `${label}: ${count}` : label}
      className="wp-rail-btn"
      style={{
        position: 'relative', width: 48, minHeight: 44, border: 0, borderRadius: 10, padding: '4px 0',
        background: 'transparent', color: disabled ? '#667085' : danger ? '#fda29b' : '#d0d5dd',
        display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 2,
        cursor: disabled ? 'not-allowed' : 'pointer', font: 'inherit', flexShrink: 0,
      }}
    >
      <span style={{ fontSize: 16, lineHeight: 1, display: 'inline-flex' }} aria-hidden="true">{icon}</span>
      <span style={{ fontSize: 10, fontWeight: 600, lineHeight: '11px', maxWidth: 46, overflow: 'hidden',
        textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{label}</span>
      {!!count && (
        <span aria-hidden="true" style={{
          position: 'absolute', top: 1, insetInlineEnd: 1, minWidth: 16, padding: '0 4px', borderRadius: 8,
          background: TONE[tone], color: '#fff', fontSize: 9, fontWeight: 800, lineHeight: '15px', textAlign: 'center',
        }}>{count > 99 ? '99+' : count}</span>
      )}
    </button>
  </Tooltip>
));
RailButton.displayName = 'RailButton';

export const RailDivider: React.FC = () => (
  <div aria-hidden="true" style={{ width: 28, height: 1, background: '#344054', margin: '4px 0', flexShrink: 0 }} />
);

export const BoardRail: React.FC<{ children: React.ReactNode; label: string }> = ({ children, label }) => (
  <RailContext.Provider value={true}>
    <nav aria-label={label} style={{
      width: 56, flexShrink: 0, background: '#0b1b33', display: 'flex', flexDirection: 'column',
      alignItems: 'center', gap: 2, padding: '6px 0', overflowY: 'auto', overflowX: 'hidden',
    }}>
      <style>{'.wp-rail-btn:hover:not(:disabled){background:#1d2939 !important;color:#fff !important}'
        + '.wp-rail-btn:focus-visible{outline:2px solid #53b1fd;outline-offset:1px}'}</style>
      {children}
    </nav>
  </RailContext.Provider>
);

export default BoardRail;

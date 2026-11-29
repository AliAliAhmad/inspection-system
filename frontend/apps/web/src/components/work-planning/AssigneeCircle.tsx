import React, { useEffect, useRef, useState } from 'react';
import { Tooltip } from 'antd';
import { useTranslation } from 'react-i18next';
import type { WorkPlanAssignment } from '@inspection/shared';
import { shortName } from '../../utils/short-name';

/** "Ali Kadhim Abbas Ahmed" -> "AK". Unchanged from the old inline circles. */
export const circleInitials = (name?: string | null) =>
  (name || '?').split(' ').map((w) => w[0]).join('').slice(0, 2).toUpperCase();

/**
 * One person's circle on a job card, with a way to take him off the job.
 *
 * Ali, 2026-11-29: "when i put the cursor an 'x' shown and when i press it, it
 * disassign it". Mouse: hovering fades the letters and lays a see-through x
 * over them; a click removes. Touch (iPad) has no hover, so the FIRST tap only
 * shows the x and the SECOND tap removes: one tap must never remove a man.
 *
 * Presses stop here: the circle sits inside the draggable job row, and without
 * this a click would also open Job Details and a press would start dragging the
 * whole job. The board drags with MouseSensor + TouchSensor (not PointerSensor),
 * so mousedown and touchstart must be stopped too, not only pointerdown.
 */
export const AssigneeCircle: React.FC<{
  assignment: WorkPlanAssignment;
  /** Omitted -> a plain circle with no x, exactly as before. */
  onRemove?: (assignment: WorkPlanAssignment) => void;
  size?: number;
}> = ({ assignment: a, onRemove, size = 16 }) => {
  const { t } = useTranslation();
  const [hovered, setHovered] = useState(false);
  const [armed, setArmed] = useState(false);
  const lastPointer = useRef<string>('mouse');
  const ref = useRef<HTMLDivElement>(null);

  // A tap anywhere else puts the x away again.
  useEffect(() => {
    if (!armed) return;
    const away = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setArmed(false);
    };
    // CAPTURE phase: every removable circle stops its own pointerdown, so a
    // bubbling listener would never hear a tap on ANOTHER circle.
    document.addEventListener('pointerdown', away, true);
    return () => document.removeEventListener('pointerdown', away, true);
  }, [armed]);

  const fullName = a.user?.full_name || 'User';
  const name = shortName(fullName);
  const showX = !!onRemove && (hovered || armed);
  const plainTitle = `${fullName}${a.is_lead ? ' ★ Lead' : ''}`;

  const handleClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!onRemove) return;
    // Mouse: the x was already under the cursor. Touch: the first tap only arms.
    if (lastPointer.current === 'mouse' || armed) {
      setArmed(false);
      setHovered(false);
      onRemove(a);
    } else {
      setArmed(true);
    }
  };

  const title = !onRemove
    ? plainTitle
    : armed
      ? t('crew_circle.tap_again', { name })
      : hovered
        ? t('crew_circle.remove', { name })
        : plainTitle;

  return (
    <Tooltip title={title}>
      <div
        ref={ref}
        role={onRemove ? 'button' : undefined}
        aria-label={onRemove ? t('crew_circle.remove', { name }) : fullName}
        data-testid={`assignee-circle-${a.id}`}
        onPointerDown={(e) => {
          lastPointer.current = e.pointerType;
          if (onRemove) e.stopPropagation();
        }}
        onMouseDown={(e) => { if (onRemove) e.stopPropagation(); }}
        onTouchStart={(e) => { if (onRemove) e.stopPropagation(); }}
        onPointerEnter={(e) => { if (e.pointerType === 'mouse') setHovered(true); }}
        onPointerLeave={(e) => { if (e.pointerType === 'mouse') setHovered(false); }}
        onClick={handleClick}
        style={{
          position: 'relative',
          width: size,
          height: size,
          borderRadius: '50%',
          fontSize: size / 2,
          fontWeight: 700,
          background: a.is_lead ? '#faad14' : '#1890ff',
          color: '#fff',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
          cursor: onRemove ? 'pointer' : 'default',
        }}
      >
        <span style={{ opacity: showX ? 0.3 : 1 }}>{circleInitials(a.user?.full_name)}</span>
        {showX && (
          <span
            aria-hidden
            style={{
              position: 'absolute',
              inset: 0,
              borderRadius: '50%',
              background: 'rgba(255, 77, 79, 0.55)',
              color: '#fff',
              fontSize: size * 0.75,
              lineHeight: `${size}px`,
              textAlign: 'center',
              fontWeight: 700,
            }}
          >
            ×
          </span>
        )}
      </div>
    </Tooltip>
  );
};

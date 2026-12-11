import React, { useState } from 'react';
import { Button, Card, Input, Popconfirm, Typography, message } from 'antd';
import { CheckCircleOutlined } from '@ant-design/icons';
import { useTranslation } from 'react-i18next';
import { defectsApi } from '@inspection/shared';

const { Text } = Typography;

/**
 * "Check found OK" (Ali, 2026-12-12): "sometimes we are busy so the inspection
 * finding take time for the repair so we repair without noticing that it is a
 * defect from inspection, so when i press it it considered done."
 *
 * Only for a defect an INSPECTION found and that is still open. His choices:
 * it CLOSES the defect, the note is optional, admins + engineers (the server
 * decides and its reason is shown). A plan job for the defect is marked done.
 */
export const FoundOkButton: React.FC<{
  defect?: { id: number; inspection_id?: number | null; status?: string } | null;
  onDone: () => void;
}> = ({ defect, onDone }) => {
  const { t } = useTranslation();
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  if (!defect?.inspection_id || ['closed', 'false_alarm'].includes(defect.status || '')) return null;

  const press = () => {
    setBusy(true);
    defectsApi.foundOk(defect.id, note.trim() || undefined)
      .then(() => {
        message.success(t('found_ok.done'));
        setNote('');
        onDone();
      })
      .catch((err: any) => message.error(err?.response?.data?.message || t('found_ok.failed')))
      .finally(() => setBusy(false));
  };

  return (
    <Card size="small" style={{ marginBottom: 16, borderColor: '#b7eb8f', background: '#f6ffed' }}>
      <Text strong>{t('found_ok.title')}</Text>
      <div><Text type="secondary" style={{ fontSize: 12 }}>{t('found_ok.help')}</Text></div>
      <div style={{ display: 'flex', gap: 8, marginTop: 8, flexWrap: 'wrap' }}>
        <Input
          style={{ flex: '1 1 220px' }}
          maxLength={500}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder={t('found_ok.note_placeholder')}
          aria-label={t('found_ok.note_placeholder')}
        />
        <Popconfirm
          title={t('found_ok.confirm')}
          okText={t('found_ok.button')}
          cancelText={t('common.cancel', 'Cancel')}
          onConfirm={press}
        >
          <Button type="primary" icon={<CheckCircleOutlined />} loading={busy}
            style={{ background: '#389e0d', borderColor: '#389e0d' }}>
            {t('found_ok.button')}
          </Button>
        </Popconfirm>
      </div>
    </Card>
  );
};

export default FoundOkButton;

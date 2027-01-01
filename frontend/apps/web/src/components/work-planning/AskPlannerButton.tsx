import React, { useEffect, useRef, useState } from 'react';
import { Alert, Button, Drawer, Empty, Input, Space, Spin, Tag, Typography, message } from 'antd';
import { MessageOutlined, SendOutlined } from '@ant-design/icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { workPlansApi, type PlannerChatItem } from '@inspection/shared';
import { shortBaghdadTime } from '../../utils/pool-freshness';

const { Text } = Typography;

/**
 * Talk to the planner (AI planner step 6, Ali 2027-01-01: "1a 2b 3b").
 * Ask why a job sits on its day, or tell it to move a job / star an order.
 * The server decides what may change (AI mode only, the morning check's guard);
 * in Manual mode it only answers. An answer can take minutes, so the question
 * is sent, then the answer is fetched every few seconds until it is ready.
 */
export const AskPlannerButton: React.FC<{ aiMode: boolean }> = ({ aiMode }) => {
  const { t, i18n } = useTranslation();
  const rtl = i18n.language === 'ar';
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [waitingFor, setWaitingFor] = useState<number | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const { data: history, refetch } = useQuery({
    queryKey: ['work-plans', 'planner-chat'],
    queryFn: () => workPlansApi.getPlannerChat().then((r) => r.data.data),
    enabled: open,
  });

  const { data: pending } = useQuery({
    queryKey: ['work-plans', 'planner-chat', waitingFor],
    queryFn: () => workPlansApi.getPlannerAnswer(waitingFor!).then((r) => r.data.data),
    enabled: waitingFor !== null,
    refetchInterval: 3000,
  });

  useEffect(() => {
    if (!pending || pending.status === 'running') return;
    setWaitingFor(null);
    refetch();
    // A move or a star changes the board; show it.
    if (pending.changes.length) queryClient.invalidateQueries({ queryKey: ['work-plans'] });
  }, [pending, refetch, queryClient]);

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: 'end' });
  }, [history, waitingFor]);

  const ask = useMutation({
    mutationFn: (question: string) => workPlansApi.askPlanner(question).then((r) => r.data.data),
    onSuccess: (item) => {
      setText('');
      setWaitingFor(item.run_id);
      refetch();
    },
    onError: (err: any) =>
      message.error(err?.response?.data?.message || err?.response?.data?.error || t('planner_chat.failed')),
  });

  const send = () => {
    const question = text.trim();
    if (question && waitingFor === null) ask.mutate(question);
  };

  const changeLine = (c: PlannerChatItem['changes'][number]) =>
    c.kind === 'move'
      ? t('planner_chat.moved', { job: c.job_id, date: c.date })
      : t('planner_chat.starred', { order: c.order, week: c.week_start });

  return (
    <>
      <Button size="small" icon={<MessageOutlined />} onClick={() => setOpen(true)} data-testid="ask-planner">
        {t('planner_chat.button')}
      </Button>
      <Drawer title={t('planner_chat.title')} open={open} onClose={() => setOpen(false)} width={460}
              placement={rtl ? 'left' : 'right'}>
        {!aiMode && <Alert type="info" showIcon message={t('planner_chat.manual_note')} style={{ marginBottom: 12 }} />}
        <div style={{ minHeight: 200 }}>
          {!history?.length ? (
            <Empty description={t('planner_chat.empty')} image={Empty.PRESENTED_IMAGE_SIMPLE} />
          ) : history.map((item) => (
            <div key={item.run_id} style={{ marginBottom: 14 }} data-testid="planner-chat-item">
              <div style={{ textAlign: rtl ? 'left' : 'right' }}>
                <span style={{ display: 'inline-block', background: '#e6f4ff', borderRadius: 8, padding: '6px 10px',
                               maxWidth: '85%', whiteSpace: 'pre-line', textAlign: 'start' }}>
                  {item.question}
                </span>
                <div><Text type="secondary" style={{ fontSize: 11 }}>{shortBaghdadTime(item.asked_at, rtl)}</Text></div>
              </div>
              <div style={{ marginTop: 6 }}>
                {item.status === 'running' ? (
                  <Space size={6}><Spin size="small" /><Text type="secondary">{t('planner_chat.thinking')}</Text></Space>
                ) : (
                  <span style={{ display: 'inline-block', background: '#f5f5f5', borderRadius: 8, padding: '6px 10px',
                                 maxWidth: '85%', whiteSpace: 'pre-line' }}>
                    {item.answer}
                  </span>
                )}
                {item.changes.length > 0 && (
                  <div style={{ marginTop: 4 }}>
                    {item.changes.map((c, i) => (
                      <Tag key={i} color={item.status === 'undone' ? 'default' : 'green'} style={{ marginTop: 2 }}>
                        {t('planner_chat.changed')}: {changeLine(c)}
                      </Tag>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          <div ref={bottom} />
        </div>
        <Space.Compact style={{ width: '100%', marginTop: 8 }}>
          <Input.TextArea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onPressEnter={(e) => { if (!e.shiftKey) { e.preventDefault(); send(); } }}
            placeholder={t('planner_chat.placeholder')}
            autoSize={{ minRows: 1, maxRows: 4 }}
            maxLength={1000}
            disabled={waitingFor !== null}
            data-testid="planner-chat-input"
          />
          <Button type="primary" icon={<SendOutlined />} onClick={send}
                  loading={ask.isPending || waitingFor !== null} disabled={!text.trim()}>
            {t('planner_chat.send')}
          </Button>
        </Space.Compact>
      </Drawer>
    </>
  );
};

export default AskPlannerButton;

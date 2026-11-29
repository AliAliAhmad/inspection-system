import React, { useMemo, useState, useEffect } from 'react';
import { Modal, Checkbox, Radio, Space, Divider, Typography, Tag, Button } from 'antd';
import { FilePdfOutlined, InfoCircleOutlined, GlobalOutlined } from '@ant-design/icons';
import { useTranslation } from 'react-i18next';
import type { PdfFilters, WorkPlanDay } from '@inspection/shared';

const { Text } = Typography;

interface PdfFilterModalProps {
  open: boolean;
  loading?: boolean;
  /**
   * The days of the plan — used to render day checkboxes. Each entry must
   * have the ISO date string and a display label.
   */
  days: WorkPlanDay[];
  onCancel: () => void;
  /**
   * Called when the user clicks Generate.
   * - filters: the selected filter payload (undefined if all defaults)
   * - lang: the language the PDF should be rendered in ('en' | 'ar')
   */
  onGenerate: (filters: PdfFilters | undefined, lang: string) => void;
}

type BerthChoice = 'both' | 'east' | 'west';
type TradeChoice = 'both' | 'MECH' | 'ELEC';
type JobType = 'pm' | 'defect' | 'corrective' | 'inspection';
type TaskKind = 'operations' | 'notes';
type TaskJobType = 'pm' | 'defect' | 'corrective';

// 'corrective' was missing: unticking ANY type then dropped every COM job.
const ALL_JOB_TYPES: JobType[] = ['pm', 'defect', 'corrective', 'inspection'];
const ALL_TASK_KINDS: TaskKind[] = ['operations', 'notes'];
const ALL_TASK_JOB_TYPES: TaskJobType[] = ['pm', 'defect', 'corrective'];

export const PdfFilterModal: React.FC<PdfFilterModalProps> = ({
  open,
  loading = false,
  days,
  onCancel,
  onGenerate,
}) => {
  const { t, i18n } = useTranslation();

  // All days selected by default
  const allDayDates = useMemo(() => days.map((d) => d.date), [days]);

  const [selectedDays, setSelectedDays] = useState<string[]>(allDayDates);
  const [berth, setBerth] = useState<BerthChoice>('both');
  const [trade, setTrade] = useState<TradeChoice>('both');
  const [selectedJobTypes, setSelectedJobTypes] = useState<JobType[]>(ALL_JOB_TYPES);
  // Ali, 2026-11-29: tasks OFF by default; when on, he picks what to keep.
  const [tasksOn, setTasksOn] = useState(false);
  const [taskKinds, setTaskKinds] = useState<TaskKind[]>(ALL_TASK_KINDS);
  const [taskJobTypes, setTaskJobTypes] = useState<TaskJobType[]>(ALL_TASK_JOB_TYPES);
  // PDF language — defaults to the current UI language, user can override
  const [pdfLang, setPdfLang] = useState<string>(
    (i18n.language || 'en').startsWith('ar') ? 'ar' : 'en',
  );

  // Re-sync day selection when the plan changes
  useEffect(() => {
    if (open) {
      setSelectedDays(allDayDates);
      setBerth('both');
      setTrade('both');
      setSelectedJobTypes(ALL_JOB_TYPES);
      setTasksOn(false);
      setTaskKinds(ALL_TASK_KINDS);
      setTaskJobTypes(ALL_TASK_JOB_TYPES);
      setPdfLang((i18n.language || 'en').startsWith('ar') ? 'ar' : 'en');
    }
  }, [open, allDayDates, i18n.language]);

  const totalSelectedJobs = useMemo(() => {
    return days
      .filter((d) => selectedDays.includes(d.date))
      .reduce((sum, d) => sum + (d.total_jobs || 0), 0);
  }, [days, selectedDays]);

  const toggleAllDays = (checked: boolean) => {
    setSelectedDays(checked ? allDayDates : []);
  };

  const handleGenerate = () => {
    // Build filter payload. Omit keys that match the default ("all selected")
    // so the backend treats them as "no filter" and skips unnecessary work.
    const filters: PdfFilters = {};

    if (selectedDays.length > 0 && selectedDays.length < allDayDates.length) {
      filters.days = [...selectedDays].sort();
    }
    if (berth !== 'both') {
      filters.berths = [berth];
    }
    if (trade !== 'both') {
      filters.work_centers = [trade];
    }
    if (selectedJobTypes.length < ALL_JOB_TYPES.length) {
      filters.job_types = [...selectedJobTypes];
    }
    if (tasksOn) {
      filters.tasks = [...taskKinds];
      if (taskJobTypes.length < ALL_TASK_JOB_TYPES.length) {
        filters.task_job_types = [...taskJobTypes];
      }
    }

    const hasAnyFilter = Object.keys(filters).length > 0;
    onGenerate(hasAnyFilter ? filters : undefined, pdfLang);
  };

  // Determine if this is a "default" request (no actual filters applied)
  const isDefault =
    selectedDays.length === allDayDates.length &&
    berth === 'both' &&
    trade === 'both' &&
    selectedJobTypes.length === ALL_JOB_TYPES.length &&
    !tasksOn;

  // Build day label (e.g. "Monday, 06 Apr")
  const dayLabel = (d: WorkPlanDay): string => {
    const date = new Date(d.date);
    return date.toLocaleDateString('en-US', {
      weekday: 'short',
      day: '2-digit',
      month: 'short',
    });
  };

  const tasksIncomplete = tasksOn && (taskKinds.length === 0 || taskJobTypes.length === 0);
  const canGenerate = !loading && selectedDays.length > 0 && selectedJobTypes.length > 0
    && !tasksIncomplete;

  return (
    <Modal
      open={open}
      title={
        <Space>
          <FilePdfOutlined style={{ color: '#d4380d' }} />
          <span>Customize PDF Output</span>
        </Space>
      }
      onCancel={onCancel}
      width={560}
      footer={[
        <Button key="cancel" onClick={onCancel} disabled={loading}>
          Cancel
        </Button>,
        <Button
          key="generate"
          type="primary"
          icon={<FilePdfOutlined />}
          loading={loading}
          disabled={!canGenerate}
          onClick={handleGenerate}
          style={{
            background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
            borderColor: '#667eea',
          }}
        >
          {isDefault ? 'Generate Full Week PDF' : 'Generate Filtered PDF'}
        </Button>,
      ]}
    >
      <div style={{ padding: '4px 0 0' }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'flex-start',
            gap: 8,
            padding: '8px 12px',
            background: '#f0f5ff',
            border: '1px solid #d6e4ff',
            borderRadius: 6,
            marginBottom: 16,
            fontSize: 12,
            color: '#595959',
            lineHeight: '18px',
          }}
        >
          <InfoCircleOutlined style={{ color: '#1890ff', fontSize: 14, marginTop: 2 }} />
          <div>
            Pick the days, berth, trade, and job types you want in the PDF.
            Defaults show the <strong>full week</strong>. Days with no jobs are never printed.
          </div>
        </div>

        {/* ── Language ─────────────────────────────────── */}
        <div style={{ marginBottom: 14 }}>
          <Text strong style={{ fontSize: 13, display: 'block', marginBottom: 6 }}>
            <GlobalOutlined style={{ marginRight: 4 }} />
            Language / اللغة
          </Text>
          <Radio.Group value={pdfLang} onChange={(e) => setPdfLang(e.target.value)}>
            <Radio.Button value="en">English</Radio.Button>
            <Radio.Button value="ar">العربية</Radio.Button>
          </Radio.Group>
        </div>

        <Divider style={{ margin: '10px 0' }} />

        {/* ── Days ─────────────────────────────────── */}
        <div style={{ marginBottom: 14 }}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: 6,
            }}
          >
            <Text strong style={{ fontSize: 13 }}>
              Days
            </Text>
            <Space size={4}>
              <Tag color="blue" style={{ fontSize: 10 }}>
                {totalSelectedJobs} jobs
              </Tag>
              <a
                onClick={() => toggleAllDays(true)}
                style={{ fontSize: 11 }}
              >
                All
              </a>
              <span style={{ color: '#d9d9d9' }}>|</span>
              <a
                onClick={() => toggleAllDays(false)}
                style={{ fontSize: 11 }}
              >
                None
              </a>
            </Space>
          </div>
          <Checkbox.Group
            value={selectedDays}
            onChange={(vals) => setSelectedDays(vals as string[])}
            style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}
          >
            {days.map((d) => (
              <Checkbox key={d.id} value={d.date}>
                <span style={{ fontSize: 12 }}>
                  {dayLabel(d)} <Text type="secondary" style={{ fontSize: 10 }}>({d.total_jobs})</Text>
                </span>
              </Checkbox>
            ))}
          </Checkbox.Group>
        </div>

        <Divider style={{ margin: '10px 0' }} />

        {/* ── Berth ─────────────────────────────────── */}
        <div style={{ marginBottom: 14 }}>
          <Text strong style={{ fontSize: 13, display: 'block', marginBottom: 6 }}>
            Berth
          </Text>
          <Radio.Group value={berth} onChange={(e) => setBerth(e.target.value)}>
            <Radio.Button value="both">Both</Radio.Button>
            <Radio.Button value="east">East</Radio.Button>
            <Radio.Button value="west">West</Radio.Button>
          </Radio.Group>
        </div>

        <Divider style={{ margin: '10px 0' }} />

        {/* ── Trade ─────────────────────────────────── */}
        <div style={{ marginBottom: 14 }}>
          <Text strong style={{ fontSize: 13, display: 'block', marginBottom: 6 }}>
            Trade
          </Text>
          <Radio.Group value={trade} onChange={(e) => setTrade(e.target.value)}>
            <Radio.Button value="both">Both</Radio.Button>
            <Radio.Button value="MECH">Mechanical</Radio.Button>
            <Radio.Button value="ELEC">Electrical</Radio.Button>
          </Radio.Group>
          {trade !== 'both' && (
            <Text
              type="secondary"
              style={{ fontSize: 10, display: 'block', marginTop: 4 }}
            >
              Dual-trade (ELME) jobs always appear because both teams need them.
            </Text>
          )}
        </div>

        <Divider style={{ margin: '10px 0' }} />

        {/* ── Job Types ─────────────────────────────────── */}
        <div>
          <Text strong style={{ fontSize: 13, display: 'block', marginBottom: 6 }}>
            Job Types
          </Text>
          <Checkbox.Group
            value={selectedJobTypes}
            onChange={(vals) => setSelectedJobTypes(vals as JobType[])}
          >
            <Space size={16}>
              <Checkbox value="pm">PM</Checkbox>
              <Checkbox value="defect">Defects</Checkbox>
              <Checkbox value="corrective">COM / other</Checkbox>
              <Checkbox value="inspection">Inspections</Checkbox>
            </Space>
          </Checkbox.Group>
        </div>

        <Divider style={{ margin: '10px 0' }} />

        {/* ── Tasks under the jobs ─────────────────────────────────── */}
        <div
          style={{
            padding: 12,
            borderRadius: 8,
            background: tasksOn ? '#f3f8f4' : '#fafafa',
            border: `1px solid ${tasksOn ? '#9cc7a8' : '#e8e8e8'}`,
          }}
        >
          <Checkbox checked={tasksOn} onChange={(e) => setTasksOn(e.target.checked)}>
            <Text strong style={{ fontSize: 13 }}>{t('pdf_tasks.tasks_title')}</Text>
          </Checkbox>
          <Text type="secondary" style={{ fontSize: 11, display: 'block', marginTop: 4 }}>
            {t('pdf_tasks.tasks_hint')}
          </Text>
          {tasksOn && (
            <div style={{ paddingInlineStart: 24, marginTop: 10, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div>
                <Text strong style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>
                  {t('pdf_tasks.which_tasks')}
                </Text>
                <Checkbox.Group value={taskKinds} onChange={(v) => setTaskKinds(v as TaskKind[])}>
                  <Space direction="vertical" size={2}>
                    <Checkbox value="operations">{t('pdf_tasks.operations')}</Checkbox>
                    <Checkbox value="notes">{t('pdf_tasks.notes')}</Checkbox>
                  </Space>
                </Checkbox.Group>
              </div>
              <div>
                <Text strong style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>
                  {t('pdf_tasks.under_which')}
                </Text>
                <Checkbox.Group value={taskJobTypes} onChange={(v) => setTaskJobTypes(v as TaskJobType[])}>
                  <Space size={16}>
                    <Checkbox value="pm">PRM</Checkbox>
                    <Checkbox value="defect">Defect</Checkbox>
                    <Checkbox value="corrective">COM / other</Checkbox>
                  </Space>
                </Checkbox.Group>
              </div>
              {tasksIncomplete && (
                <Text type="danger" style={{ fontSize: 11 }}>{t('pdf_tasks.pick_one')}</Text>
              )}
            </div>
          )}
        </div>

        {selectedDays.length === 0 && (
          <Text type="danger" style={{ fontSize: 11, display: 'block', marginTop: 10 }}>
            Please select at least one day.
          </Text>
        )}
        {selectedJobTypes.length === 0 && (
          <Text type="danger" style={{ fontSize: 11, display: 'block', marginTop: 4 }}>
            Please select at least one job type.
          </Text>
        )}
      </div>
    </Modal>
  );
};

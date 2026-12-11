/**
 * Pick by machine (Ali, 2026-12-04): "a button … a pop-up … equipment type … the
 * equipment card … the orders open … I can choose … press apply … when I press
 * generate it will order them and if there is more time he can put more."
 *
 * Machine types -> machine cards -> one machine's open orders with tick boxes,
 * plus "+ Add a job by hand". Apply turns the ticked orders into ⭐ must-do
 * (Generate already places those first). Plan: tasks/pick-by-machine.md.
 * Mockup Ali approved: https://claude.ai/artifact/BPn4dpMbPoSoRPteJJrfkx
 */
import React, { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { RailButton, useRail } from './BoardRail';
import {
  Button, Checkbox, Empty, Input, InputNumber, Modal, Segmented, Select, Spin, Tag, Tooltip,
  Typography, message,
} from 'antd';
import { AppstoreOutlined, PlusOutlined } from '@ant-design/icons';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { lastPmApi, workPlansApi, type LastPmList, type MustDoTarget } from '@inspection/shared';
import { useEqtAvailability } from './EqtAvailability';
import { usePartsStatus } from './PartsStatus';
import { usePrmOverdue, formatDue } from './PrmOverdue';
import {
  buildMachineTypes, findMachines, sortMachines, starChanges, orderKey,
  type MachineSort, type MachineStatus, type OrderKind, type PickedMachine,
} from '../../utils/machine-picker';

const { Text } = Typography;

const STATUS_COLOR: Record<MachineStatus, string> = {
  stopped: 'red', parts: 'orange', working: 'green', unknown: 'default',
};
const KINDS: OrderKind[] = ['pm', 'defect', 'corrective'];

type Step = 'types' | 'machines' | 'orders';

const Tile: React.FC<{ value: React.ReactNode; label: string; danger?: boolean }> = ({ value, label, danger }) => (
  <div style={{ background: '#fafafa', borderRadius: 4, padding: '4px 0', display: 'flex',
                flexDirection: 'column', alignItems: 'center', minWidth: 0 }}>
    <span style={{ fontSize: 16, fontWeight: 700, color: danger ? '#a8071a' : '#1f1f1f' }}>{value}</span>
    <span style={{ fontSize: 10, color: '#595959', whiteSpace: 'nowrap' }}>{label}</span>
  </div>
);

const MachinePicker: React.FC<{ planId: number }> = ({ planId }) => {
  const { t, i18n } = useTranslation();
  const isAr = i18n.language?.startsWith('ar');
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const rail = useRail();
  const [step, setStep] = useState<Step>('types');
  const [typeKey, setTypeKey] = useState<string | null>(null);
  const [machineId, setMachineId] = useState<number | null>(null);
  const [search, setSearch] = useState('');
  const [sort, setSort] = useState<MachineSort>('risk');
  const [initial, setInitial] = useState<Record<string, boolean> | null>(null);
  const [ticked, setTicked] = useState<Record<string, boolean>>({});
  const [handText, setHandText] = useState('');
  const [handType, setHandType] = useState<'pm' | 'corrective'>('corrective');
  const [handHours, setHandHours] = useState<number | null>(2);
  const [handTrade, setHandTrade] = useState<'ELME' | 'MECH' | 'ELEC'>('ELME');

  const mustDoKey = ['work-plan-must-do', planId];
  const machinesQ = useQuery({
    queryKey: ['machine-picker', planId],
    queryFn: () => workPlansApi.getMachinePicker(planId).then((r) => r.data),
    enabled: open,
    staleTime: 60000,
  });
  // The whole pool (both berths): the SAME list the board's pool reads.
  const poolQ = useQuery({
    queryKey: ['available-jobs', 'all', planId],
    queryFn: () => workPlansApi.getAvailableJobs({ plan_id: planId }).then((r) => r.data),
    enabled: open,
  });
  const mustDoQ = useQuery({
    queryKey: mustDoKey,
    queryFn: () => workPlansApi.getMustDo(planId).then((r) => r.data),
    enabled: open,
  });
  const lastPmQ = useQuery({
    queryKey: ['last-pm'],
    queryFn: () => lastPmApi.get().then((r) => r.data.data as LastPmList),
    enabled: open,
    staleTime: 10 * 60 * 1000,
    retry: false,
  });
  const { data: eqt } = useEqtAvailability();
  const { data: parts } = usePartsStatus();
  const { data: prm } = usePrmOverdue();

  const types = useMemo(() => buildMachineTypes({
    machines: machinesQ.data?.machines ?? [],
    pool: poolQ.data,
    eqt, parts, prm,
    lastPm: lastPmQ.data,
  }), [machinesQ.data, poolQ.data, eqt, parts, prm, lastPmQ.data]);

  const allOrders = useMemo(() => types.flatMap((ty) => ty.machines.flatMap((m) => m.orders)), [types]);
  const targets = useMemo(() => {
    const map: Record<string, MustDoTarget> = {};
    allOrders.forEach((o) => { map[o.key] = o.target; });
    return map;
  }, [allOrders]);

  // Start every visible order ticked if it is ALREADY ⭐ — once per opening.
  useEffect(() => {
    if (!open || initial || !mustDoQ.data || !poolQ.data || !machinesQ.data) return;
    const marks = mustDoQ.data;
    const start: Record<string, boolean> = {};
    allOrders.forEach((o) => {
      start[o.key] = 'sap_order_number' in o.target
        ? marks.order_numbers.includes(o.target.sap_order_number)
        : marks.defect_ids.includes(o.target.defect_id);
    });
    setInitial(start);
    setTicked(start);
  }, [open, initial, mustDoQ.data, poolQ.data, machinesQ.data, allOrders]);

  const changes = useMemo(
    () => starChanges(initial ?? {}, ticked, targets), [initial, ticked, targets]);
  const dirty = changes.add.length + changes.remove.length > 0;
  const chosen = allOrders.filter((o) => ticked[o.key]);
  const chosenHours = Math.round(chosen.reduce((s, o) => s + o.hours, 0) * 10) / 10;

  const reset = () => {
    setStep('types'); setTypeKey(null); setMachineId(null); setSearch('');
    setInitial(null); setTicked({}); setHandText(''); setHandHours(2);
  };
  const close = () => {
    if (!dirty) { setOpen(false); reset(); return; }
    Modal.confirm({
      title: t('machine_picker.discard_title'),
      content: t('machine_picker.discard_body'),
      okText: t('machine_picker.discard_ok'),
      okButtonProps: { danger: true },
      cancelText: t('machine_picker.keep_editing'),
      onOk: () => { setOpen(false); reset(); },
    });
  };

  const apply = useMutation({
    mutationFn: () => workPlansApi.bulkMustDo(planId, changes).then((r) => r.data),
    onSuccess: (data) => {
      queryClient.setQueryData(mustDoKey, data);
      message.success(t('machine_picker.applied'));
      setOpen(false);
      reset();
    },
    onError: (err: any) => message.error(err?.response?.data?.message || t('machine_picker.save_failed')),
  });

  const addHand = useMutation({
    mutationFn: (equipmentId: number) => workPlansApi.addManualMustDo(planId, {
      equipment_id: equipmentId,
      description: handText.normalize('NFC').trim(),
      job_type: handType,
      estimated_hours: handHours ?? 0,
      work_center: handTrade,
    }).then((r) => r.data),
    onSuccess: (data) => {
      const { order_number, ...marks } = data;
      queryClient.setQueryData(mustDoKey, marks);
      // Already starred on the server: ticked AND part of the starting point,
      // so Apply never sends it again (and Cancel never undoes it).
      const key = orderKey({ sap_order_number: order_number });
      setInitial((prev) => ({ ...(prev ?? {}), [key]: true }));
      setTicked((prev) => ({ ...prev, [key]: true }));
      setHandText('');
      queryClient.invalidateQueries({ queryKey: ['available-jobs'] });
      message.success(t('machine_picker.added'));
    },
    onError: (err: any) => message.error(err?.response?.data?.message || t('machine_picker.save_failed')),
  });

  const type = types.find((ty) => ty.key === typeKey) ?? null;
  const machine: PickedMachine | null = useMemo(
    () => types.flatMap((ty) => ty.machines).find((m) => m.id === machineId) ?? null,
    [types, machineId]);
  const found = useMemo(() => findMachines(types, search), [types, search]);
  const failed = machinesQ.isError || poolQ.isError || mustDoQ.isError;
  const loading = !failed && (machinesQ.isLoading || poolQ.isLoading || mustDoQ.isLoading || !initial);

  const statusTag = (status: MachineStatus) => (
    <Tooltip title={status === 'unknown' ? t('machine_picker.status_stale') : undefined}>
      <Tag color={STATUS_COLOR[status]} style={{ marginInlineEnd: 0 }}>{t(`machine_picker.status_${status}`)}</Tag>
    </Tooltip>
  );
  const prmTag = (due: number | null) => due == null ? null : (
    <Tag color={due < 0 ? 'red' : 'orange'} style={{ marginInlineEnd: 0 }}>PRM {formatDue(due)} h</Tag>
  );
  const goMachine = (m: PickedMachine) => {
    const owner = types.find((ty) => ty.machines.some((x) => x.id === m.id));
    setTypeKey(owner?.key ?? null);
    setMachineId(m.id);
    setStep('orders');
  };

  const crumbs = (
    <Text type="secondary" style={{ fontSize: 13 }}>
      <a onClick={() => { setStep('types'); setMachineId(null); }}>{t('machine_picker.all_types')}</a>
      {type && step !== 'types' && <> › <a onClick={() => { setStep('machines'); setMachineId(null); }}>
        {isAr && type.labelAr ? type.labelAr : type.label}</a></>}
      {machine && step === 'orders' && <> › {machine.code}</>}
    </Text>
  );

  const typesStep = (
    <>
      <Input.Search allowClear placeholder={t('machine_picker.search')} value={search}
        onChange={(e) => setSearch(e.target.value)} style={{ maxWidth: 320, marginBottom: 16 }} />
      {search.trim() ? (
        found.length ? (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {found.map((m) => (
              <Button key={m.id} onClick={() => goMachine(m)}>
                {m.code} · {m.orders.length} {t('machine_picker.tile_orders')}
              </Button>
            ))}
          </div>
        ) : <Empty />
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 12 }}>
          {types.map((ty) => (
            <button key={ty.key} type="button" onClick={() => { setTypeKey(ty.key); setStep('machines'); }}
              style={{ textAlign: 'start', border: '1px solid #d9d9d9', borderRadius: 8, padding: 14,
                       background: '#fff', cursor: 'pointer', display: 'flex', flexDirection: 'column', gap: 8 }}>
              <span style={{ fontSize: 16, fontWeight: 600, color: '#1f1f1f' }}>
                {isAr && ty.labelAr ? ty.labelAr : ty.label}
              </span>
              <span style={{ fontSize: 13, color: '#434343' }}>
                {t('machine_picker.type_line', { machines: ty.machines.length, orders: ty.orders, hours: ty.hours })}
              </span>
              <span style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {ty.count.stopped > 0 && <Tag color="red">{t('machine_picker.stopped_n', { count: ty.count.stopped })}</Tag>}
                {ty.count.parts > 0 && <Tag color="orange">{t('machine_picker.parts_n', { count: ty.count.parts })}</Tag>}
                {ty.count.working > 0 && <Tag color="green">{t('machine_picker.working_n', { count: ty.count.working })}</Tag>}
                {ty.count.unknown > 0 && <Tag>{t('machine_picker.unknown_n', { count: ty.count.unknown })}</Tag>}
              </span>
            </button>
          ))}
        </div>
      )}
    </>
  );

  const windowDays = machinesQ.data?.breakdowns.window_days ?? 30;
  const machinesStep = type && (
    <>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 12 }}>
        <Text strong style={{ fontSize: 16, flex: 1 }}>
          {isAr && type.labelAr ? type.labelAr : type.label} · {t('machine_picker.machines_n', { count: type.machines.length })}
        </Text>
        <Segmented value={sort} onChange={(v) => setSort(v as MachineSort)} options={[
          { value: 'risk', label: t('machine_picker.sort_risk') },
          { value: 'orders', label: t('machine_picker.sort_orders') },
          { value: 'az', label: t('machine_picker.sort_az') },
        ]} />
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))', gap: 10 }}>
        {sortMachines(type.machines, sort).map((m) => {
          const picked = m.orders.filter((o) => ticked[o.key]).length;
          return (
            <button key={m.id} type="button" onClick={() => goMachine(m)}
              style={{ textAlign: 'start', borderRadius: 8, padding: 10, cursor: 'pointer',
                       display: 'flex', flexDirection: 'column', gap: 8,
                       border: picked ? '2px solid #1677ff' : '1px solid #d9d9d9',
                       background: picked ? '#f0f7ff' : '#fff' }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <span style={{ fontSize: 15, fontWeight: 700, color: '#1f1f1f', flex: 1 }}>{m.code}</span>
                {statusTag(m.status)}
              </span>
              <span style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 4 }}>
                <Tile value={m.orders.length} label={t('machine_picker.tile_orders')} />
                <Tile value={m.hours} label={t('machine_picker.tile_hours')} />
                <Tile value={m.breakdowns ?? '–'} label={t('machine_picker.tile_breaks')} danger={(m.breakdowns ?? 0) >= 3} />
                <Tile value={m.pmDays ?? '–'} label={t('machine_picker.tile_pm')} />
              </span>
              {(m.prmDue != null || picked > 0) && (
                <span style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                  {prmTag(m.prmDue)}
                  {picked > 0 && <Tag color="blue" style={{ marginInlineEnd: 0 }}>
                    {t('machine_picker.chosen_on_machine', { count: picked })}</Tag>}
                </span>
              )}
            </button>
          );
        })}
      </div>
      <Text type="secondary" style={{ display: 'block', fontSize: 12, marginTop: 10 }}>
        {t('machine_picker.tiles_help', { days: windowDays })}
      </Text>
    </>
  );

  const handValid = !!handText.trim() && handHours != null && handHours >= 0.25 && handHours <= 24;
  const ordersStep = machine && (
    <>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginBottom: 12 }}>
        <Text strong style={{ fontSize: 20 }}>{machine.code}</Text>
        {statusTag(machine.status)}
        {prmTag(machine.prmDue)}
        <span style={{ flex: 1 }} />
        <span style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 72px)', gap: 6 }}>
          <Tile value={machine.orders.length} label={t('machine_picker.tile_orders')} />
          <Tile value={machine.hours} label={t('machine_picker.tile_hours')} />
          <Tile value={machine.breakdowns ?? '–'} label={t('machine_picker.tile_breaks')} danger={(machine.breakdowns ?? 0) >= 3} />
          <Tile value={machine.pmDays ?? '–'} label={t('machine_picker.tile_pm')} />
        </span>
      </div>
      {machine.orders.length === 0 && <Text type="secondary">{t('machine_picker.no_orders')}</Text>}
      {KINDS.map((kind) => {
        const rows = machine.orders.filter((o) => o.kind === kind);
        if (!rows.length) return null;
        return (
          <div key={kind} style={{ marginBottom: 12 }}>
            <Text type="secondary" style={{ fontSize: 12, fontWeight: 600 }}>
              {t(`machine_picker.kind_${kind}`)} · {rows.length}
            </Text>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 6 }}>
              {rows.map((o) => (
                <label key={o.key} style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '10px 12px',
                  borderRadius: 6, cursor: 'pointer', minHeight: 44,
                  border: ticked[o.key] ? '1px solid #91caff' : '1px solid #f0f0f0',
                  background: ticked[o.key] ? '#f0f7ff' : '#fff' }}>
                  <Checkbox checked={!!ticked[o.key]}
                    onChange={(e) => setTicked((prev) => ({ ...prev, [o.key]: e.target.checked }))} />
                  <Text type="secondary" style={{ fontSize: 13, width: 120, flexShrink: 0 }}>
                    {o.isManual ? t('machine_picker.by_hand') : o.label}
                  </Text>
                  <span style={{ flex: 1, minWidth: 0, fontSize: 14 }}>{o.description}</span>
                  {o.waitingParts && <Tag color="orange" style={{ marginInlineEnd: 0 }}>{t('machine_picker.waiting_parts')}</Tag>}
                  <span style={{ width: 56, textAlign: 'end', flexShrink: 0 }}>{o.hours} h</span>
                </label>
              ))}
            </div>
          </div>
        );
      })}
      {machine.orders.length > 0 && (
        <Button size="small" onClick={() => setTicked((prev) => {
          const next = { ...prev };
          machine.orders.forEach((o) => { next[o.key] = true; });
          return next;
        })}>{t('machine_picker.tick_all')}</Button>
      )}
      <div style={{ marginTop: 16 }}>
        <Text type="secondary" style={{ fontSize: 12, fontWeight: 600 }}>{t('machine_picker.add_by_hand')}</Text>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginTop: 6, padding: '10px 12px',
                      border: '1px dashed #1677ff', borderRadius: 6, background: '#fafcff' }}>
          <Input aria-label={t('machine_picker.what_job')} placeholder={t('machine_picker.what_job')}
            value={handText} maxLength={500} onChange={(e) => setHandText(e.target.value)}
            style={{ flex: '1 1 240px', minWidth: 0 }} />
          <Select value={handType} onChange={setHandType} style={{ width: 150 }} options={[
            { value: 'corrective', label: t('machine_picker.kind_corrective') },
            { value: 'pm', label: t('machine_picker.kind_pm') },
          ]} />
          <Select value={handTrade} onChange={setHandTrade} style={{ width: 140 }} options={[
            { value: 'ELME', label: t('machine_picker.trade_both') },
            { value: 'MECH', label: t('machine_picker.trade_mech') },
            { value: 'ELEC', label: t('machine_picker.trade_elec') },
          ]} />
          <InputNumber aria-label={t('machine_picker.hours')} min={0.25} max={24} step={0.5}
            value={handHours} onChange={(v) => setHandHours(v)} suffix="h" style={{ width: 110 }} />
          <Button type="primary" icon={<PlusOutlined />} disabled={!handValid} loading={addHand.isPending}
            onClick={() => addHand.mutate(machine.id)}>{t('machine_picker.add')}</Button>
        </div>
        <Text type="secondary" style={{ fontSize: 12 }}>{t('machine_picker.added_hint')}</Text>
      </div>
    </>
  );

  const stepText = t(`machine_picker.step_${step}`);
  return (
    <>
      {rail ? (
        <RailButton icon={<AppstoreOutlined />} label={t('board_rail.machines')} onClick={() => setOpen(true)} />
      ) : (
      <Button size="small" icon={<AppstoreOutlined />} onClick={() => setOpen(true)}
        style={{ fontSize: 11, color: '#0958d9', borderColor: '#91caff' }}>
        {t('machine_picker.button')}
      </Button>
      )}
      <Modal
        open={open}
        onCancel={close}
        width={1080}
        destroyOnHidden
        title={
          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <span>{t('machine_picker.title')}</span>
            {step !== 'types' && crumbs}
            <Text type="secondary" style={{ fontSize: 13, fontWeight: 400 }}>{stepText}</Text>
          </div>
        }
        footer={
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
            <span style={{ flex: 1, textAlign: 'start' }}>
              <Text strong>{t('machine_picker.chosen_total', { count: chosen.length, hours: chosenHours })}</Text>
              {dirty && <Text type="secondary"> · {t('machine_picker.changes', { add: changes.add.length, remove: changes.remove.length })}</Text>}
            </span>
            {step !== 'types' && (
              <Button onClick={() => { if (step === 'orders') { setStep(typeKey ? 'machines' : 'types'); setMachineId(null); } else setStep('types'); }}>
                {t('machine_picker.back')}
              </Button>
            )}
            <Button onClick={close}>{t('machine_picker.cancel')}</Button>
            <Button type="primary" disabled={!dirty} loading={apply.isPending} onClick={() => apply.mutate()}>
              {t('machine_picker.apply')}
            </Button>
          </div>
        }
      >
        {failed ? (
          <div style={{ padding: 48, textAlign: 'center' }}>
            <Text type="danger">{t('machine_picker.load_failed')}</Text>{' '}
            <Button size="small" onClick={() => { machinesQ.refetch(); poolQ.refetch(); mustDoQ.refetch(); }}>
              {t('machine_picker.retry')}
            </Button>
          </div>
        ) : loading ? (
          <div style={{ padding: 48, textAlign: 'center' }}><Spin tip={t('machine_picker.loading')} /></div>
        ) : step === 'types' ? typesStep : step === 'machines' ? machinesStep : ordersStep}
      </Modal>
    </>
  );
};

export default MachinePicker;

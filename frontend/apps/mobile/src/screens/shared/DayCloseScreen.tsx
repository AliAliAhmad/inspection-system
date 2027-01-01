import React, { useMemo, useState } from 'react';
import {
  View,
  Text,
  FlatList,
  TouchableOpacity,
  StyleSheet,
  ActivityIndicator,
  RefreshControl,
  Modal,
  TextInput,
  Alert,
  ScrollView,
} from 'react-native';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { workPlansApi, localDay, parseHours, stepDay } from '@inspection/shared';
import type { DayCloseJob, DayCloseTruth } from '@inspection/shared';
import KeyboardLift, { KEYBOARD_SWAP_ROOM } from '../../components/common/KeyboardLift';

/**
 * Close the Day on the phone (Ali, 2026-12-30) — the same answers as the web
 * page `DayClosePage.tsx`, made for a thumb in the yard. One person says, for
 * each job of the day: Done, or Not done + reason + hours left. The AI
 * planner's morning check reads these answers; a job nobody answers for is
 * moved to the next day.
 *
 * The server decides who sees and may close what (`day_close.may_close`), so
 * this screen draws exactly what it is given and shows its refusals as they are.
 */

type Berth = 'all' | 'east' | 'west';

const TRUTH_COLOR: Record<DayCloseTruth, { bg: string; fg: string }> = {
  done: { bg: '#e8f5e9', fg: '#2e7d32' },
  partly: { bg: '#fff8e1', fg: '#b26a00' },
  not_done: { bg: '#ffebee', fg: '#c62828' },
  no_report: { bg: '#eeeeee', fg: '#616161' },
};

export default function DayCloseScreen() {
  const { t, i18n } = useTranslation();
  const isRTL = i18n.language === 'ar';
  const queryClient = useQueryClient();
  const today = localDay(new Date());
  const [date, setDate] = useState(today);
  const [berth, setBerth] = useState<Berth>('all');
  const [asking, setAsking] = useState<DayCloseJob | null>(null);
  const [reason, setReason] = useState<string | null>(null);
  const [hoursText, setHoursText] = useState('');
  const [notes, setNotes] = useState('');

  const query = useQuery({
    queryKey: ['work-plans', 'day-close', date, berth],
    queryFn: () =>
      workPlansApi.getDayClose(date, berth === 'all' ? undefined : berth).then((r) => r.data.data),
  });
  const data = query.data;
  const jobs = data?.jobs ?? [];
  const counts = data?.counts ?? {};

  const close = useMutation({
    mutationFn: (vars: { jobId: number; body: Parameters<typeof workPlansApi.closeDayJob>[1] }) =>
      workPlansApi.closeDayJob(vars.jobId, vars.body),
    onSuccess: () => {
      setAsking(null);
      queryClient.invalidateQueries({ queryKey: ['work-plans', 'day-close'] });
    },
    onError: (err: any) => {
      Alert.alert(
        t('day_close.title'),
        err?.response?.data?.message || err?.response?.data?.error || t('day_close.failed'),
      );
    },
  });

  const openNotDone = (job: DayCloseJob) => {
    setAsking(job);
    setReason(null);
    setHoursText(job.estimated_hours != null ? String(job.estimated_hours) : '');
    setNotes('');
  };

  // Empty = "not said"; anything else must be a real number 0..99 (the web's own range).
  const hoursLeft = useMemo(() => {
    if (hoursText.trim() === '') return { ok: true, value: null as number | null };
    const n = parseHours(hoursText);
    return n !== null && n <= 99 ? { ok: true, value: n } : { ok: false, value: null };
  }, [hoursText]);

  const saveNotDone = () => {
    if (!asking || !reason || !hoursLeft.ok) return;
    close.mutate({
      jobId: asking.job_id,
      body: {
        outcome: 'not_done',
        reason,
        remaining_hours: hoursLeft.value,
        notes: notes.normalize('NFC').trim() || undefined,
      },
    });
  };

  const prevArrow = isRTL ? '›' : '‹';
  const nextArrow = isRTL ? '‹' : '›';
  const atToday = date >= today;

  const renderJob = ({ item: job }: { item: DayCloseJob }) => {
    const color = TRUTH_COLOR[job.truth];
    return (
      <View style={styles.card} testID={`day-close-job-${job.job_id}`}>
        <View style={styles.cardTop}>
          <Text style={styles.machine} numberOfLines={1}>{job.machine || t('day_close.no_machine')}</Text>
          <View style={[styles.tag, { backgroundColor: color.bg }]}>
            <Text style={[styles.tagText, { color: color.fg }]}>{t(`day_close.truth_${job.truth}`)}</Text>
          </View>
          {job.source === 'sap' && (
            <View style={styles.tag}><Text style={styles.tagText}>{t('day_close.by_sap')}</Text></View>
          )}
          {job.source === 'worker' && (
            <View style={styles.tag}><Text style={styles.tagText}>{t('day_close.timer_running')}</Text></View>
          )}
        </View>
        {!!job.description && <Text style={styles.description}>{job.description}</Text>}
        <Text style={styles.meta}>
          {job.sap_order_number ? `#${job.sap_order_number} · ` : ''}
          {job.estimated_hours != null ? `${job.estimated_hours} ${t('day_close.h')} · ` : ''}
          {job.crew.length ? job.crew.join(', ') : t('day_close.no_crew')}
        </Text>
        {!!job.reason && job.reason !== 'still_running' && (
          <Text style={styles.reasonLine}>
            {t(`day_close.reason_${job.reason}`)}
            {job.remaining_hours != null ? ` · ${t('day_close.hours_left', { hours: job.remaining_hours })}` : ''}
          </Text>
        )}
        {job.can_close && !data?.is_future && (
          <View style={styles.buttons}>
            <TouchableOpacity
              testID={`day-close-done-${job.job_id}`}
              style={[styles.button, styles.doneButton, close.isPending && styles.buttonOff]}
              disabled={close.isPending}
              onPress={() => close.mutate({ jobId: job.job_id, body: { outcome: 'done' } })}
            >
              <Text style={styles.doneText}>✅ {t('day_close.done')}</Text>
            </TouchableOpacity>
            <TouchableOpacity
              testID={`day-close-not-done-${job.job_id}`}
              style={[styles.button, styles.notDoneButton, close.isPending && styles.buttonOff]}
              disabled={close.isPending}
              onPress={() => openNotDone(job)}
            >
              <Text style={styles.notDoneText}>❌ {t('day_close.not_done')}</Text>
            </TouchableOpacity>
          </View>
        )}
      </View>
    );
  };

  return (
    <View testID="day-close-screen" style={styles.container}>
      <Text style={styles.subtitle}>{t('day_close.subtitle')}</Text>

      <View style={styles.dayNav}>
        <TouchableOpacity
          testID="day-close-prev-day"
          accessibilityLabel={t('day_close.prev_day')}
          style={styles.arrow}
          onPress={() => setDate(stepDay(date, -1, today))}
        >
          <Text style={styles.arrowText}>{prevArrow}</Text>
        </TouchableOpacity>
        <Text style={styles.dayText}>{date}</Text>
        <TouchableOpacity
          testID="day-close-next-day"
          accessibilityLabel={t('day_close.next_day')}
          style={[styles.arrow, atToday && styles.arrowOff]}
          disabled={atToday}
          onPress={() => setDate(stepDay(date, 1, today))}
        >
          <Text style={styles.arrowText}>{nextArrow}</Text>
        </TouchableOpacity>
      </View>

      <View style={styles.segment}>
        {(['all', 'east', 'west'] as Berth[]).map((b) => (
          <TouchableOpacity
            key={b}
            testID={`day-close-berth-${b}`}
            style={[styles.segmentItem, berth === b && styles.segmentOn]}
            onPress={() => setBerth(b)}
          >
            <Text style={[styles.segmentText, berth === b && styles.segmentTextOn]}>
              {t(b === 'all' ? 'day_close.all_berths' : `day_close.${b}`)}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      <View style={styles.counts}>
        {(['no_report', 'done', 'partly', 'not_done'] as DayCloseTruth[]).map((truth) =>
          counts[truth] ? (
            <View key={truth} style={[styles.tag, { backgroundColor: TRUTH_COLOR[truth].bg }]}>
              <Text style={[styles.tagText, { color: TRUTH_COLOR[truth].fg }]}>
                {t(`day_close.truth_${truth}`)}: {counts[truth]}
              </Text>
            </View>
          ) : null,
        )}
      </View>

      {query.isLoading ? (
        <ActivityIndicator style={{ marginTop: 40 }} />
      ) : query.isError ? (
        <Text style={styles.notice}>{t('day_close.load_failed')}</Text>
      ) : data && !data.available ? (
        <Text style={styles.notice}>{t('day_close.no_week')}</Text>
      ) : (
        <FlatList
          data={jobs}
          keyExtractor={(job) => String(job.job_id)}
          renderItem={renderJob}
          contentContainerStyle={{ paddingBottom: 24 }}
          refreshControl={<RefreshControl refreshing={query.isRefetching} onRefresh={() => query.refetch()} />}
          ListEmptyComponent={<Text style={styles.notice}>{t('day_close.nothing')}</Text>}
        />
      )}

      <Modal visible={!!asking} transparent animationType="slide" onRequestClose={() => setAsking(null)}>
        <KeyboardLift style={styles.sheetBackdrop}>
          <View style={styles.sheet} testID="day-close-why-sheet">
            <ScrollView keyboardShouldPersistTaps="handled">
            <Text style={styles.sheetTitle}>{t('day_close.why_title', { machine: asking?.machine || '' })}</Text>
            <Text style={styles.label}>{t('day_close.pick_reason')}</Text>
            <View style={styles.reasons}>
              {(data?.reasons ?? []).map((r) => (
                <TouchableOpacity
                  key={r}
                  testID={`day-close-reason-${r}`}
                  style={[styles.reasonChip, reason === r && styles.reasonChipOn]}
                  onPress={() => setReason(r)}
                >
                  <Text style={[styles.reasonText, reason === r && styles.reasonTextOn]}>
                    {t(`day_close.reason_${r}`)}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
            <Text style={styles.label}>{t('day_close.hours_left_label')}</Text>
            <TextInput
              testID="day-close-hours-left"
              style={[styles.input, !hoursLeft.ok && styles.inputBad]}
              value={hoursText}
              onChangeText={setHoursText}
              keyboardType="decimal-pad"
              maxLength={5}
            />
            {!hoursLeft.ok && <Text style={styles.bad}>{t('day_close.hours_invalid')}</Text>}
            <TextInput
              testID="day-close-notes"
              style={[styles.input, styles.notes, { textAlign: isRTL ? 'right' : 'left' }]}
              value={notes}
              onChangeText={setNotes}
              placeholder={t('day_close.notes')}
              multiline
              maxLength={500}
            />
            <View style={styles.buttons}>
              <TouchableOpacity style={[styles.button, styles.cancelButton]} onPress={() => setAsking(null)}>
                <Text style={styles.cancelText}>{t('common.cancel', 'Cancel')}</Text>
              </TouchableOpacity>
              <TouchableOpacity
                testID="day-close-save"
                style={[styles.button, styles.saveButton, (!reason || !hoursLeft.ok || close.isPending) && styles.buttonOff]}
                disabled={!reason || !hoursLeft.ok || close.isPending}
                onPress={saveNotDone}
              >
                {close.isPending ? (
                  <ActivityIndicator color="#fff" />
                ) : (
                  <Text style={styles.saveText}>{t('day_close.save')}</Text>
                )}
              </TouchableOpacity>
            </View>
            </ScrollView>
          </View>
        </KeyboardLift>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f5f5f5', padding: 12 },
  subtitle: { fontSize: 13, color: '#616161', marginBottom: 8 },
  dayNav: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', marginBottom: 8 },
  arrow: { width: 48, height: 44, alignItems: 'center', justifyContent: 'center', borderRadius: 8, backgroundColor: '#fff' },
  arrowOff: { opacity: 0.35 },
  arrowText: { fontSize: 26, color: '#1565c0', fontWeight: '600' },
  dayText: { fontSize: 17, fontWeight: '600', marginHorizontal: 16, color: '#212121' },
  segment: { flexDirection: 'row', backgroundColor: '#fff', borderRadius: 8, padding: 3, marginBottom: 8 },
  segmentItem: { flex: 1, paddingVertical: 9, alignItems: 'center', borderRadius: 6 },
  segmentOn: { backgroundColor: '#1565c0' },
  segmentText: { fontSize: 14, color: '#424242' },
  segmentTextOn: { color: '#fff', fontWeight: '600' },
  counts: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 8 },
  card: { backgroundColor: '#fff', borderRadius: 10, padding: 12, marginBottom: 8 },
  cardTop: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 6 },
  machine: { fontSize: 16, fontWeight: '700', color: '#212121', flexShrink: 1 },
  tag: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: 10, backgroundColor: '#eeeeee' },
  tagText: { fontSize: 12, color: '#424242' },
  description: { fontSize: 14, color: '#212121', marginTop: 6 },
  meta: { fontSize: 12, color: '#757575', marginTop: 4 },
  reasonLine: { fontSize: 12, color: '#c62828', marginTop: 4 },
  buttons: { flexDirection: 'row', gap: 10, marginTop: 10 },
  button: { flex: 1, minHeight: 48, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  buttonOff: { opacity: 0.4 },
  doneButton: { backgroundColor: '#2e7d32' },
  doneText: { color: '#fff', fontSize: 15, fontWeight: '700' },
  notDoneButton: { backgroundColor: '#fff', borderWidth: 1.5, borderColor: '#c62828' },
  notDoneText: { color: '#c62828', fontSize: 15, fontWeight: '700' },
  notice: { textAlign: 'center', color: '#757575', marginTop: 40, fontSize: 14 },
  sheetBackdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(0,0,0,0.4)' },
  sheet: { flexShrink: 1, backgroundColor: '#fff', borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 16, paddingBottom: KEYBOARD_SWAP_ROOM },
  sheetTitle: { fontSize: 16, fontWeight: '700', marginBottom: 10, color: '#212121' },
  label: { fontSize: 13, color: '#616161', marginTop: 8, marginBottom: 6 },
  reasons: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  reasonChip: { paddingHorizontal: 12, paddingVertical: 10, borderRadius: 18, borderWidth: 1, borderColor: '#bdbdbd' },
  reasonChipOn: { backgroundColor: '#c62828', borderColor: '#c62828' },
  reasonText: { fontSize: 14, color: '#424242' },
  reasonTextOn: { color: '#fff', fontWeight: '600' },
  input: { borderWidth: 1, borderColor: '#bdbdbd', borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 15 },
  inputBad: { borderColor: '#c62828' },
  bad: { color: '#c62828', fontSize: 12, marginTop: 4 },
  notes: { marginTop: 10, minHeight: 60, textAlignVertical: 'top' },
  cancelButton: { backgroundColor: '#eeeeee' },
  cancelText: { color: '#424242', fontSize: 15, fontWeight: '600' },
  saveButton: { backgroundColor: '#c62828' },
  saveText: { color: '#fff', fontSize: 15, fontWeight: '700' },
});

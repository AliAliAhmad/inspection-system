/**
 * The ONE "finish this job" window, used by My Work Plan, Job Execution and the
 * big buttons. It shows what the clock counted; a job under 5 minutes or still
 * on pause needs a yes, or the real hours (Ali, 2027-01-01). The server keeps
 * both numbers: the typed one counts, the clock's stays in the job's log.
 */
import React, { useState } from 'react';
import {
  ActivityIndicator, I18nManager, Modal, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View,
} from 'react-native';
import { useTranslation } from 'react-i18next';
import {
  durationParts, finishCheck, parseWorkedHours,
  type ClockFields, type CompleteTrackingJobPayload,
} from '@inspection/shared';
import KeyboardLift, { KEYBOARD_SWAP_ROOM } from './common/KeyboardLift';

type T = (key: string, options?: Record<string, unknown>) => string;

/** "3 h 57 min", "1 min", "22 sec" in the reader's language. */
export function durationLabel(t: T, seconds: number): string {
  const { h, m, s } = durationParts(seconds);
  if (h === 0 && m === 0) return t('finish_job.sec', { n: s });
  const parts = [];
  if (h > 0) parts.push(t('finish_job.h', { n: h }));
  if (m > 0) parts.push(t('finish_job.min', { n: m }));
  return parts.join(' ');
}

interface Props {
  visible: boolean;
  clock: ClockFields | null | undefined;
  pending: boolean;
  onCancel: () => void;
  onFinish: (payload: CompleteTrackingJobPayload) => void;
}

export default function FinishJobModal({ visible, onCancel, ...rest }: Props) {
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onCancel}>
      {/* Mounted only while open, so every job starts with an empty form. */}
      {visible && <FinishForm onCancel={onCancel} {...rest} />}
    </Modal>
  );
}

function FinishForm({ clock, pending, onCancel, onFinish }: Omit<Props, 'visible'>) {
  const { t, i18n } = useTranslation();
  const arabic = i18n.language === 'ar';
  const inputAlign = { textAlign: arabic ? 'right' : 'left' } as const;
  // In a right-to-left layout Android already starts text at the right, and FLIPS an
  // explicit 'right'. It is needed only until the app restarts after a language change.
  const align = arabic && !I18nManager.isRTL ? ({ textAlign: 'right' } as const) : undefined;
  const [check] = useState(() => finishCheck(clock, new Date()));
  const [confirmed, setConfirmed] = useState(false);
  const [hoursText, setHoursText] = useState('');
  const [notes, setNotes] = useState('');
  const [problem, setProblem] = useState<string | null>(null);

  const finish = () => {
    const typed = hoursText.trim() !== '';
    const hours = parseWorkedHours(hoursText);
    if (typed && hours === null) {
      setProblem(t('finish_job.bad_hours'));
      return;
    }
    if (check.mustConfirm && !typed && !confirmed) {
      setProblem(t('finish_job.must_confirm'));
      return;
    }
    onFinish({
      work_notes: notes.normalize('NFC').trim() || undefined,
      actual_hours: hours ?? undefined,
      time_confirmed: !typed && confirmed ? true : undefined,
    });
  };

  return (
    <KeyboardLift style={styles.overlay}>
      <View style={styles.sheet}>
        <ScrollView keyboardShouldPersistTaps="handled">
          <Text style={[styles.title, align]}>{t('finish_job.title')}</Text>
          <Text style={[styles.clock, align]} testID="finish-clock">
            {t('finish_job.counted', { time: durationLabel(t as T, check.seconds) })}
          </Text>
          {check.stillPaused && (
            <Text style={[styles.warning, align]}>{t('finish_job.still_paused')}</Text>
          )}
          {check.mustConfirm && (
            <TouchableOpacity
              testID="finish-time-right"
              style={[styles.yes, confirmed && styles.yesOn]}
              onPress={() => { setConfirmed(!confirmed); setHoursText(''); setProblem(null); }}
            >
              <Text style={[styles.yesText, confirmed && styles.yesTextOn]}>
                {confirmed ? '☑' : '☐'} {t('finish_job.time_is_right')}
              </Text>
            </TouchableOpacity>
          )}
          <Text style={[styles.label, align]}>
            {t(check.mustConfirm ? 'finish_job.or_type' : 'finish_job.different')}
          </Text>
          <TextInput
            testID="finish-real-hours"
            style={[styles.input, styles.hours]}
            value={hoursText}
            onChangeText={(text) => { setHoursText(text); setConfirmed(false); setProblem(null); }}
            keyboardType="decimal-pad"
            placeholder="1.5"
            placeholderTextColor="#9e9e9e"
            maxLength={5}
          />
          <TextInput
            testID="work-notes-input"
            style={[styles.input, styles.notes, inputAlign]}
            value={notes}
            onChangeText={setNotes}
            placeholder={t('finish_job.notes')}
            placeholderTextColor="#9e9e9e"
            multiline
            maxLength={2000}
          />
          {problem && <Text style={[styles.problem, align]}>{problem}</Text>}
          <View style={styles.actions}>
            <TouchableOpacity style={styles.cancel} onPress={onCancel}>
              <Text style={styles.cancelText}>{t('common.cancel', 'Cancel')}</Text>
            </TouchableOpacity>
            <TouchableOpacity
              testID="complete-confirm-btn"
              style={styles.finish}
              onPress={finish}
              disabled={pending}
            >
              {pending
                ? <ActivityIndicator color="#fff" size="small" />
                : <Text style={styles.finishText}>{t('finish_job.finish')}</Text>}
            </TouchableOpacity>
          </View>
        </ScrollView>
      </View>
    </KeyboardLift>
  );
}

const styles = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'flex-end' },
  sheet: { backgroundColor: '#fff', borderTopLeftRadius: 20, borderTopRightRadius: 20, padding: 20, paddingBottom: KEYBOARD_SWAP_ROOM, maxHeight: '90%' },
  title: { fontSize: 20, fontWeight: 'bold', color: '#212121', marginBottom: 8 },
  clock: { fontSize: 16, color: '#212121' },
  warning: { fontSize: 14, color: '#e65100', marginTop: 6 },
  yes: { marginTop: 12, minHeight: 48, justifyContent: 'center', paddingHorizontal: 14, borderRadius: 8, borderWidth: 1, borderColor: '#bdbdbd' },
  yesOn: { borderColor: '#2e7d32', backgroundColor: '#e8f5e9' },
  yesText: { fontSize: 15, color: '#424242' },
  yesTextOn: { color: '#2e7d32', fontWeight: '600' },
  label: { fontSize: 14, color: '#616161', marginTop: 12 },
  input: { borderWidth: 1, borderColor: '#e0e0e0', borderRadius: 8, padding: 12, marginTop: 6, fontSize: 15, color: '#212121' },
  hours: { textAlign: 'center', fontSize: 18 },
  notes: { height: 70, textAlignVertical: 'top', marginTop: 10 },
  problem: { color: '#c62828', fontSize: 14, marginTop: 10 },
  actions: { flexDirection: 'row', justifyContent: 'flex-end', marginTop: 14, gap: 12 },
  cancel: { minHeight: 48, justifyContent: 'center', paddingHorizontal: 20 },
  cancelText: { color: '#757575', fontSize: 15, fontWeight: '500' },
  finish: { minHeight: 48, minWidth: 110, justifyContent: 'center', alignItems: 'center', paddingHorizontal: 24, borderRadius: 8, backgroundColor: '#2e7d32' },
  finishText: { color: '#fff', fontSize: 15, fontWeight: 'bold' },
});

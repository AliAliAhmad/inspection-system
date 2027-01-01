import React, { useState, useCallback } from 'react';
import {
  View,
  Text,
  FlatList,
  TouchableOpacity,
  StyleSheet,
  ActivityIndicator,
  RefreshControl,
  Modal,
  ScrollView,
  Alert,
  TextInput,
  Platform,
  StatusBar,
} from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { inspectionAssignmentsApi, rosterApi, usersApi } from '@inspection/shared';
import type { AssignTeamPayload, AssignmentStats, InspectorSuggestion } from '@inspection/shared';
import { SmartBatchView, TemplateList, WorkloadBalancer } from '../../components/inspection-assignments';
import KeyboardLift from '../../components/common/KeyboardLift';

const STATUS_COLORS: Record<string, string> = {
  unassigned: '#757575',
  assigned: '#1976D2',
  in_progress: '#FF9800',
  mech_complete: '#9C27B0',
  elec_complete: '#9C27B0',
  both_complete: '#00BCD4',
  assessment_pending: '#FF5722',
  completed: '#4CAF50',
};

const PENDING_LABELS: Record<string, string> = {
  both_inspections: 'Pending: Both inspections',
  mechanical_inspection: 'Pending: Mechanical inspection',
  electrical_inspection: 'Pending: Electrical inspection',
  both_verdicts: 'Pending: Both verdicts',
  mechanical_verdict: 'Pending: Mechanical verdict',
  electrical_verdict: 'Pending: Electrical verdict',
};

interface AssignmentItem {
  id: number;
  equipment_id: number;
  equipment?: {
    name: string;
    equipment_type: string;
    serial_number: string;
    berth?: string;
  };
  berth?: string;
  status: string;
  pending_on?: string;
  mechanical_inspector_id?: number;
  electrical_inspector_id?: number;
  mechanical_inspector?: { id: number; full_name: string };
  electrical_inspector?: { id: number; full_name: string };
  list_target_date: string;
  list_shift: string;
  list_status: string;
}

interface InspectorOption {
  id: number;
  full_name: string;
  role: string;
  specialization: string;
  covering_for?: { id: number; full_name: string };
  isOnLeave?: boolean;
  isOnShift?: boolean;
}

function Badge({ label, color }: { label: string; color: string }) {
  return (
    <View style={[styles.badge, { backgroundColor: color }]}>
      <Text style={styles.badgeText}>{label.replace(/_/g, ' ')}</Text>
    </View>
  );
}

function StatCard({ label, value, color = '#1976D2' }: { label: string; value: number | string; color?: string }) {
  return (
    <View style={styles.statCard}>
      <Text style={[styles.statValue, { color }]}>{value}</Text>
      <Text style={styles.statLabel}>{label}</Text>
    </View>
  );
}

function AssignmentCard({
  assignment,
  onAssign,
  onAISuggest,
}: {
  assignment: AssignmentItem;
  onAssign: (a: AssignmentItem) => void;
  onAISuggest: (a: AssignmentItem) => void;
}) {
  const statusColor = STATUS_COLORS[assignment.status] ?? '#757575';
  const isCompleted = assignment.status === 'completed';
  const isUnassigned = assignment.status === 'unassigned';

  return (
    <View style={styles.card}>
      <View style={styles.cardHeader}>
        <View style={styles.badgeRow}>
          <Badge label={assignment.status} color={statusColor} />
          <Badge
            label={assignment.list_shift}
            color={assignment.list_shift === 'day' ? '#FFC107' : '#3F51B5'}
          />
        </View>
        <Text style={styles.dateText}>
          {new Date(assignment.list_target_date).toLocaleDateString()}
        </Text>
      </View>

      <Text style={styles.equipmentName}>
        {assignment.equipment?.name || `Equipment #${assignment.equipment_id}`}
      </Text>

      <View style={styles.cardInfoRow}>
        <Text style={styles.cardLabel}>Type: </Text>
        <Text style={styles.cardValue}>{assignment.equipment?.equipment_type || '-'}</Text>
      </View>

      <View style={styles.cardInfoRow}>
        <Text style={styles.cardLabel}>Berth: </Text>
        <Text style={styles.cardValue}>{assignment.berth || assignment.equipment?.berth || '-'}</Text>
      </View>

      {assignment.pending_on && PENDING_LABELS[assignment.pending_on] && (
        <Text style={styles.pendingText}>{PENDING_LABELS[assignment.pending_on]}</Text>
      )}

      <View style={styles.inspectorsSection}>
        <View style={styles.inspectorRow}>
          <Text style={styles.inspectorLabel}>Mech: </Text>
          <Text style={styles.inspectorValue}>
            {assignment.mechanical_inspector?.full_name || '—'}
          </Text>
        </View>
        <View style={styles.inspectorRow}>
          <Text style={styles.inspectorLabel}>Elec: </Text>
          <Text style={styles.inspectorValue}>
            {assignment.electrical_inspector?.full_name || '—'}
          </Text>
        </View>
      </View>

      <View style={styles.cardActions}>
        <TouchableOpacity
          testID={`inspection-assign-btn-${assignment.id}`}
          style={[styles.assignButton, isCompleted && styles.assignButtonDisabled]}
          onPress={() => onAssign(assignment)}
          disabled={isCompleted}
        >
          <Text style={[styles.assignButtonText, isCompleted && styles.assignButtonTextDisabled]}>
            {assignment.mechanical_inspector_id ? 'Reassign' : 'Assign'}
          </Text>
        </TouchableOpacity>

        {isUnassigned && (
          <TouchableOpacity
            style={styles.aiButton}
            onPress={() => onAISuggest(assignment)}
          >
            <Text style={styles.aiButtonText}>🤖 AI</Text>
          </TouchableOpacity>
        )}
      </View>
    </View>
  );
}

function SuggestionCard({ suggestion, type }: { suggestion: InspectorSuggestion | null; type: string }) {
  const { t } = useTranslation();
  if (!suggestion) {
    return (
      <View style={styles.suggestionCard}>
        <Text style={styles.suggestionType}>{type}</Text>
        <Text style={styles.suggestionEmpty}>{t('assignments.no_inspector_available', 'No inspector available')}</Text>
      </View>
    );
  }

  const scoreColor = suggestion.match_score >= 80 ? '#4CAF50' : suggestion.match_score >= 60 ? '#FF9800' : '#E53935';

  return (
    <View style={styles.suggestionCard}>
      <View style={styles.suggestionHeader}>
        <Text style={styles.suggestionType}>{type}</Text>
        <View style={[styles.scoreBox, { backgroundColor: scoreColor }]}>
          <Text style={styles.scoreText}>{suggestion.match_score}%</Text>
        </View>
      </View>
      <Text style={styles.suggestionName}>{suggestion.name}</Text>
      <Text style={styles.suggestionDetail}>
        {suggestion.active_assignments} active • {suggestion.factors.workload} workload
      </Text>
    </View>
  );
}

type TabType = 'assignments' | 'batching' | 'templates' | 'balancer';

export default function InspectionAssignmentsScreen() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [page] = useState(1);
  const [selectedShift, setSelectedShift] = useState<'day' | 'night'>('day');
  const [generateModalVisible, setGenerateModalVisible] = useState(false);
  const [assignModalVisible, setAssignModalVisible] = useState(false);
  const [inspectorPickerVisible, setInspectorPickerVisible] = useState(false);
  const [inspectorPickerType, setInspectorPickerType] = useState<'mech' | 'elec'>('mech');
  const [selectedAssignment, setSelectedAssignment] = useState<AssignmentItem | null>(null);
  const [selectedMechInspector, setSelectedMechInspector] = useState<InspectorOption | null>(null);
  const [selectedElecInspector, setSelectedElecInspector] = useState<InspectorOption | null>(null);
  const [targetDateStr, setTargetDateStr] = useState(new Date().toISOString().split('T')[0]);
  const [aiSuggestModalVisible, setAiSuggestModalVisible] = useState(false);

  // Phase 4: Tab navigation and selection
  const [activeTab, setActiveTab] = useState<TabType>('assignments');
  const [selectedAssignmentIds, setSelectedAssignmentIds] = useState<number[]>([]);
  const [selectionMode, setSelectionMode] = useState(false);

  // Fetch stats
  const statsQuery = useQuery({
    queryKey: ['inspection-assignments', 'stats'],
    queryFn: () => inspectionAssignmentsApi.getStats().then((r) => (r.data as any)?.data as AssignmentStats),
    staleTime: 60000,
  });

  const listsQuery = useQuery({
    queryKey: ['inspection-assignments'],
    queryFn: () =>
      inspectionAssignmentsApi.getLists({ page, per_page: 100 }).then((r) => {
        return (r.data as any);
      }),
  });

  // AI Suggestion query
  const aiSuggestQuery = useQuery({
    queryKey: ['inspection-assignments', 'ai-suggest', selectedAssignment?.id],
    queryFn: () => inspectionAssignmentsApi.getAISuggestion(selectedAssignment!.id).then((r) => (r.data as any)?.data),
    enabled: aiSuggestModalVisible && !!selectedAssignment,
  });

  // Flatten all assignments from all lists
  const rawLists: any[] = listsQuery.data?.data ?? [];
  const allAssignments: AssignmentItem[] = [];
  for (const list of rawLists) {
    const assignments = list.assignments || [];
    for (const a of assignments) {
      allAssignments.push({
        ...a,
        list_target_date: list.target_date,
        list_shift: list.shift,
        list_status: list.status,
      });
    }
  }
  // Sort by date descending
  allAssignments.sort((a, b) => (b.list_target_date || '').localeCompare(a.list_target_date || ''));

  // Fetch roster availability when assign modal is open
  const assignmentDate = selectedAssignment?.list_target_date;
  const assignmentShift = selectedAssignment?.list_shift;

  const availabilityQuery = useQuery({
    queryKey: ['roster', 'day-availability', assignmentDate, assignmentShift],
    queryFn: () => rosterApi.getDayAvailability(assignmentDate!, assignmentShift),
    enabled: assignModalVisible && !!assignmentDate && !!assignmentShift,
  });

  // All inspectors (not shift-filtered) — same as web approach
  const allUsersQuery = useQuery({
    queryKey: ['users-for-assignment'],
    queryFn: () => usersApi.getForAssignment().then((r) => r.data),
    staleTime: 0,
  });

  const generateMutation = useMutation({
    mutationFn: (payload: { target_date: string; shift: 'day' | 'night' }) =>
      inspectionAssignmentsApi.generateList(payload),
    onSuccess: (res) => {
      const result = (res.data as any)?.data ?? res.data;
      queryClient.invalidateQueries({ queryKey: ['inspection-assignments'] });
      setGenerateModalVisible(false);
      Alert.alert(
        t('common.success', 'Success'),
        t('assignments.generateSuccess', { count: result?.total_assets ?? 0, defaultValue: 'List generated — {{count}} assignments created' })
      );
    },
    onError: (err: any) => {
      Alert.alert(
        t('common.error', 'Error'),
        err?.response?.data?.message || t('assignments.generateError', 'Failed to generate list')
      );
    },
  });

  const assignMutation = useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: AssignTeamPayload }) =>
      inspectionAssignmentsApi.assignTeam(id, payload),
    onSuccess: (res) => {
      const data = res.data as any;
      const autoCount = data.auto_assigned || 0;
      const msg =
        autoCount > 0
          ? `Team assigned (also auto-assigned to ${autoCount} other equipment at same berth)`
          : t('assignments.assignSuccess', 'Team assigned successfully');
      queryClient.invalidateQueries({ queryKey: ['inspection-assignments'] });
      setAssignModalVisible(false);
      setAiSuggestModalVisible(false);
      setSelectedAssignment(null);
      setSelectedMechInspector(null);
      setSelectedElecInspector(null);
      Alert.alert(t('common.success', 'Success'), msg);
    },
    onError: (err: any) => {
      Alert.alert(
        t('common.error', 'Error'),
        err?.response?.data?.message || t('assignments.assignError', 'Failed to assign team')
      );
    },
  });

  // Bulk auto-assign mutation
  const bulkAssignMutation = useMutation({
    mutationFn: (assignmentIds: number[]) =>
      inspectionAssignmentsApi.bulkAssign({ assignment_ids: assignmentIds, auto_assign: true }),
    onSuccess: (res) => {
      const summary = (res.data as any)?.summary;
      Alert.alert(
        t('common.success', 'Success'),
        `Auto-assigned ${summary?.successful || 0} of ${summary?.total || 0} assignments`
      );
      queryClient.invalidateQueries({ queryKey: ['inspection-assignments'] });
    },
    onError: (err: any) => {
      Alert.alert(t('common.error', 'Error'), err?.response?.data?.message || 'Bulk assign failed');
    },
  });

  const handleRefresh = useCallback(() => {
    listsQuery.refetch();
    statsQuery.refetch();
  }, [listsQuery, statsQuery]);

  const handleGenerate = () => {
    if (!targetDateStr) {
      Alert.alert(t('common.error', 'Error'), 'Please enter a target date');
      return;
    }
    generateMutation.mutate({ target_date: targetDateStr, shift: selectedShift });
  };

  const handleAssignPress = (assignment: AssignmentItem) => {
    setSelectedAssignment(assignment);
    setSelectedMechInspector(null);
    setSelectedElecInspector(null);
    setAssignModalVisible(true);
  };

  const handleAISuggestPress = (assignment: AssignmentItem) => {
    setSelectedAssignment(assignment);
    setAiSuggestModalVisible(true);
  };

  const handleAssignSubmit = () => {
    if (!selectedAssignment) return;
    if (!selectedMechInspector || !selectedElecInspector) {
      Alert.alert(t('common.error', 'Error'), 'Please select both inspectors');
      return;
    }
    assignMutation.mutate({
      id: selectedAssignment.id,
      payload: {
        mechanical_inspector_id: selectedMechInspector.id,
        electrical_inspector_id: selectedElecInspector.id,
      },
    });
  };

  const handleApplyAISuggestion = () => {
    if (!selectedAssignment || !aiSuggestQuery.data?.recommended) return;
    const { mechanical, electrical } = aiSuggestQuery.data.recommended;
    if (!mechanical || !electrical) {
      Alert.alert(t('common.error', 'Error'), 'AI could not find both inspectors');
      return;
    }
    assignMutation.mutate({
      id: selectedAssignment.id,
      payload: {
        mechanical_inspector_id: mechanical.id,
        electrical_inspector_id: electrical.id,
      },
    });
  };

  const handleBulkAutoAssign = () => {
    const unassignedIds = allAssignments
      .filter((a) => a.status === 'unassigned')
      .map((a) => a.id);
    if (unassignedIds.length === 0) {
      Alert.alert('Info', 'No unassigned items to auto-assign');
      return;
    }
    Alert.alert(
      'Auto-Assign All',
      `This will auto-assign ${unassignedIds.length} unassigned items using AI. Continue?`,
      [
        { text: 'Cancel', style: 'cancel' },
        { text: 'Yes, Auto-Assign', onPress: () => bulkAssignMutation.mutate(unassignedIds) },
      ]
    );
  };

  const openInspectorPicker = (type: 'mech' | 'elec') => {
    setInspectorPickerType(type);
    setInspectorPickerVisible(true);
  };

  const selectInspector = (inspector: InspectorOption) => {
    if (inspectorPickerType === 'mech') {
      setSelectedMechInspector(inspector);
    } else {
      setSelectedElecInspector(inspector);
    }
    setInspectorPickerVisible(false);
  };

  // Build availability lookup sets for highlighting (from roster data)
  const availData = (availabilityQuery.data?.data as any)?.data ?? availabilityQuery.data?.data;
  const rosterAvailable: any[] = availData?.available ?? [];
  const rosterOnLeave: any[] = availData?.on_leave ?? [];
  const availableUserIds = new Set<number>(rosterAvailable.map((u: any) => u.id));
  const onLeaveUserIds = new Set<number>(rosterOnLeave.map((u: any) => u.id));
  // SD / SN men: on shift and standby (Ali, 2027-01-01).
  const standbyUserIds = new Set<number>(rosterAvailable.filter((u: any) => u.standby).map((u: any) => u.id));

  // Build inspector options from ALL users (not shift-filtered) — matching web behavior
  const allAssignableUsers: any[] = allUsersQuery.data?.data ?? [];
  const isFieldRole = (u: any) => u.role === 'inspector' || u.role === 'specialist' || u.role === 'maintenance';

  const allMechOptions: InspectorOption[] = allAssignableUsers
    .filter((u: any) => isFieldRole(u) && u.specialization !== 'electrical')
    .map((u: any) => ({
      ...u,
      isOnLeave: onLeaveUserIds.has(u.id),
      isOnShift: availableUserIds.has(u.id),
      isStandby: standbyUserIds.has(u.id),
    }))
    // Sort: on-shift first, then off-shift, then on-leave last
    .sort((a: any, b: any) => {
      if (a.isOnShift && !b.isOnShift) return -1;
      if (!a.isOnShift && b.isOnShift) return 1;
      if (!a.isOnLeave && b.isOnLeave) return -1;
      if (a.isOnLeave && !b.isOnLeave) return 1;
      return (a.full_name || '').localeCompare(b.full_name || '');
    });

  const allElecOptions: InspectorOption[] = allAssignableUsers
    .filter((u: any) => isFieldRole(u) && u.specialization !== 'mechanical')
    .map((u: any) => ({
      ...u,
      isOnLeave: onLeaveUserIds.has(u.id),
      isOnShift: availableUserIds.has(u.id),
      isStandby: standbyUserIds.has(u.id),
    }))
    .sort((a: any, b: any) => {
      if (a.isOnShift && !b.isOnShift) return -1;
      if (!a.isOnShift && b.isOnShift) return 1;
      if (!a.isOnLeave && b.isOnLeave) return -1;
      if (a.isOnLeave && !b.isOnLeave) return 1;
      return (a.full_name || '').localeCompare(b.full_name || '');
    });

  const currentPickerOptions = inspectorPickerType === 'mech' ? allMechOptions : allElecOptions;

  const stats = statsQuery.data;
  const unassignedCount = allAssignments.filter((a) => a.status === 'unassigned').length;

  if (listsQuery.isLoading && page === 1) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color="#1976D2" />
      </View>
    );
  }

  // Get first list ID for Phase 4 operations
  const currentListId = rawLists[0]?.id;

  // Toggle selection for batch operations
  const toggleSelection = (id: number) => {
    setSelectedAssignmentIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const listHeader = (
    <>
      {/* Header row: title + generate button */}
      <View style={styles.header}>
        <Text style={styles.title}>{t('nav.inspectionAssignments', 'Assignments')}</Text>
        <TouchableOpacity testID="inspection-generate-btn" style={styles.addButton} onPress={() => setGenerateModalVisible(true)}>
          <Text style={styles.addButtonText}>+ {t('assignments.generate', 'Generate')}</Text>
        </TouchableOpacity>
      </View>

      {/* Tab Bar */}
      <View style={styles.tabBar}>
        <TouchableOpacity
          style={[styles.tabItem, activeTab === 'assignments' && styles.tabItemActive]}
          onPress={() => setActiveTab('assignments')}
        >
          <Text style={[styles.tabText, activeTab === 'assignments' && styles.tabTextActive]}>{t('assignments.assignments', 'Assignments')}</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.tabItem, activeTab === 'batching' && styles.tabItemActive]}
          onPress={() => { setActiveTab('batching'); setSelectionMode(true); }}
        >
          <Text style={[styles.tabText, activeTab === 'batching' && styles.tabTextActive]}>{t('assignments.batching', 'Batching')}</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.tabItem, activeTab === 'templates' && styles.tabItemActive]}
          onPress={() => setActiveTab('templates')}
        >
          <Text style={[styles.tabText, activeTab === 'templates' && styles.tabTextActive]}>{t('templates.title', 'Templates')}</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={[styles.tabItem, activeTab === 'balancer' && styles.tabItemActive]}
          onPress={() => setActiveTab('balancer')}
        >
          <Text style={[styles.tabText, activeTab === 'balancer' && styles.tabTextActive]}>{t('workload.balancer', 'Balancer')}</Text>
        </TouchableOpacity>
      </View>

      {/* Stats — compact inline */}
      {activeTab === 'assignments' && (
        <View style={styles.statsRow}>
          <StatCard label="Today" value={stats?.today?.total || 0} />
          <StatCard label="Unassigned" value={stats?.today?.unassigned || 0} color={stats?.today?.unassigned ? '#FF9800' : '#4CAF50'} />
          <StatCard label="Done" value={stats?.today?.completed || 0} color="#4CAF50" />
          <StatCard label="Overdue" value={stats?.overdue_count || 0} color={stats?.overdue_count ? '#E53935' : '#4CAF50'} />
          <StatCard label="Week" value={`${stats?.completion_rate || 0}%`} />
        </View>
      )}

      {/* Selection Mode Bar */}
      {selectionMode && (
        <View style={styles.selectionBar}>
          <Text style={styles.selectionText}>
            {selectedAssignmentIds.length} selected for batching
          </Text>
          <TouchableOpacity
            style={styles.selectionDoneButton}
            onPress={() => setActiveTab('batching')}
          >
            <Text style={styles.selectionDoneText}>{t('common.analyze', 'Analyze')}</Text>
          </TouchableOpacity>
        </View>
      )}

      {/* Bulk Action Button */}
      {activeTab === 'assignments' && unassignedCount > 0 && !selectionMode && (
        <TouchableOpacity
          testID="inspection-auto-assign-btn"
          style={styles.bulkButton}
          onPress={handleBulkAutoAssign}
          disabled={bulkAssignMutation.isPending}
        >
          {bulkAssignMutation.isPending ? (
            <ActivityIndicator size="small" color="#fff" />
          ) : (
            <Text style={styles.bulkButtonText}>
              Auto-Assign All ({unassignedCount})
            </Text>
          )}
        </TouchableOpacity>
      )}
    </>
  );

  return (
    <View style={styles.container} testID="inspection-assignments-screen">
      {/* Phase 4: Smart Batching View */}
      {activeTab === 'batching' && (
        <>
          {listHeader}
          <SmartBatchView
            selectedIds={selectedAssignmentIds}
            onClose={() => {
              setActiveTab('assignments');
              setSelectionMode(false);
              setSelectedAssignmentIds([]);
            }}
          />
        </>
      )}

      {/* Phase 4: Templates View */}
      {activeTab === 'templates' && (
        <>
          {listHeader}
          <TemplateList
            currentListId={currentListId}
            targetListId={currentListId}
            onTemplateApplied={() => listsQuery.refetch()}
            onClose={() => setActiveTab('assignments')}
          />
        </>
      )}

      {/* Phase 4: Workload Balancer View */}
      {activeTab === 'balancer' && (
        <>
          {listHeader}
          <WorkloadBalancer
            listId={currentListId}
            onBalanceApplied={() => listsQuery.refetch()}
            onClose={() => setActiveTab('assignments')}
          />
        </>
      )}

      {/* Main Assignments View — everything scrolls together */}
      {activeTab === 'assignments' && (
          <FlatList
            testID="inspection-assignments-list"
            data={allAssignments}
            keyExtractor={(item) => String(item.id)}
            ListHeaderComponent={listHeader}
            renderItem={({ item }) => (
              <TouchableOpacity
                onLongPress={() => {
                  setSelectionMode(true);
                  toggleSelection(item.id);
                }}
                onPress={() => {
                  if (selectionMode) {
                    toggleSelection(item.id);
                  }
                }}
                style={[
                  selectionMode && selectedAssignmentIds.includes(item.id) && styles.selectedCard,
                ]}
              >
                {selectionMode && (
                  <View style={styles.checkboxContainer}>
                    <View style={[
                      styles.checkbox,
                      selectedAssignmentIds.includes(item.id) && styles.checkboxChecked,
                    ]}>
                      {selectedAssignmentIds.includes(item.id) && (
                        <Text style={styles.checkmark}>✓</Text>
                      )}
                    </View>
                  </View>
                )}
                <AssignmentCard
                  assignment={item}
                  onAssign={handleAssignPress}
                  onAISuggest={handleAISuggestPress}
                />
              </TouchableOpacity>
            )}
            contentContainerStyle={styles.listContent}
            refreshControl={
              <RefreshControl refreshing={listsQuery.isRefetching} onRefresh={handleRefresh} />
            }
            ListEmptyComponent={
              <View style={styles.emptyContainer}>
                <Text style={styles.emptyText}>
                  {t('assignments.empty', 'No assignments. Click "Generate" to create a list.')}
                </Text>
              </View>
            }
          />
      )}

      {/* Generate Modal */}
      <Modal visible={generateModalVisible} animationType="slide" presentationStyle="pageSheet">
        <KeyboardLift style={styles.modalContainer}>
          <View style={styles.modalHeader}>
            <TouchableOpacity onPress={() => setGenerateModalVisible(false)}>
              <Text style={styles.modalCancel}>{t('common.cancel', 'Cancel')}</Text>
            </TouchableOpacity>
            <Text style={styles.modalTitle}>{t('assignments.generate', 'Generate List')}</Text>
            <TouchableOpacity testID="inspection-generate-modal-submit" onPress={handleGenerate} disabled={generateMutation.isPending}>
              {generateMutation.isPending ? (
                <ActivityIndicator size="small" color="#1976D2" />
              ) : (
                <Text style={styles.modalSave}>{t('common.generate', 'Generate')}</Text>
              )}
            </TouchableOpacity>
          </View>

          <ScrollView keyboardShouldPersistTaps="handled" style={styles.modalContent}>
            <Text style={styles.fieldLabel}>{t('assignments.targetDate', 'Target Date')}</Text>
            <TextInput
              testID="inspection-generate-date-input"
              style={styles.dateInput}
              value={targetDateStr}
              onChangeText={setTargetDateStr}
              placeholder={t('common.date_format_hint', 'YYYY-MM-DD')}
              placeholderTextColor="#999"
            />

            <Text style={styles.fieldLabel}>{t('assignments.shift', 'Shift')}</Text>
            <View style={styles.shiftRow}>
              <TouchableOpacity
                testID="inspection-generate-shift-day"
                style={[styles.shiftButton, selectedShift === 'day' && styles.shiftButtonActive]}
                onPress={() => setSelectedShift('day')}
              >
                <Text
                  style={[
                    styles.shiftButtonText,
                    selectedShift === 'day' && styles.shiftButtonTextActive,
                  ]}
                >
                  Day
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                testID="inspection-generate-shift-night"
                style={[
                  styles.shiftButton,
                  selectedShift === 'night' && styles.shiftButtonActiveNight,
                ]}
                onPress={() => setSelectedShift('night')}
              >
                <Text
                  style={[
                    styles.shiftButtonText,
                    selectedShift === 'night' && styles.shiftButtonTextActive,
                  ]}
                >
                  Night
                </Text>
              </TouchableOpacity>
            </View>
          </ScrollView>
        </KeyboardLift>
      </Modal>

      {/* Assign Team Modal */}
      <Modal visible={assignModalVisible} animationType="slide" presentationStyle="pageSheet">
        <View style={styles.modalContainer}>
          <View style={styles.modalHeader}>
            <TouchableOpacity
              testID="inspection-assign-modal-cancel"
              onPress={() => {
                setAssignModalVisible(false);
                setSelectedAssignment(null);
              }}
            >
              <Text style={styles.modalCancel}>{t('common.cancel', 'Cancel')}</Text>
            </TouchableOpacity>
            <Text style={styles.modalTitle}>{t('assignments.assignTeam', 'Assign Team')}</Text>
            <TouchableOpacity testID="inspection-assign-modal-submit" onPress={handleAssignSubmit} disabled={assignMutation.isPending}>
              {assignMutation.isPending ? (
                <ActivityIndicator size="small" color="#1976D2" />
              ) : (
                <Text style={styles.modalSave}>{t('common.save', 'Assign')}</Text>
              )}
            </TouchableOpacity>
          </View>

          <ScrollView style={styles.modalContent}>
            {selectedAssignment && (
              <View style={styles.equipmentInfo}>
                <Text style={styles.equipmentInfoTitle}>
                  {selectedAssignment.equipment?.name || `Equipment #${selectedAssignment.equipment_id}`}
                </Text>
                <Text style={styles.equipmentInfoDetail}>
                  {selectedAssignment.equipment?.equipment_type || '-'} • Berth: {selectedAssignment.berth || '-'}
                </Text>
                <Text style={styles.equipmentInfoDetail}>
                  {selectedAssignment.list_target_date} • {selectedAssignment.list_shift?.toUpperCase()} Shift
                </Text>
              </View>
            )}

            {(availabilityQuery.isLoading || allUsersQuery.isLoading) ? (
              <View style={styles.loadingContainer}>
                <ActivityIndicator size="small" color="#1976D2" />
                <Text style={styles.loadingText}>{t('assignments.loading_inspectors', 'Loading available inspectors...')}</Text>
              </View>
            ) : (
              <>
                <Text style={styles.fieldLabel}>
                  {t('assignments.mechInspector', 'Mechanical Inspector')}
                </Text>
                <TouchableOpacity
                  style={styles.inspectorPickerButton}
                  onPress={() => openInspectorPicker('mech')}
                >
                  <Text
                    style={[
                      styles.inspectorPickerText,
                      !selectedMechInspector && styles.placeholderText,
                    ]}
                  >
                    {selectedMechInspector
                      ? `${selectedMechInspector.full_name}${selectedMechInspector.covering_for ? ` (Covering)` : ''}`
                      : 'Select mechanical inspector...'}
                  </Text>
                  <Text style={styles.chevron}>▼</Text>
                </TouchableOpacity>

                <Text style={styles.fieldLabel}>
                  {t('assignments.elecInspector', 'Electrical Inspector')}
                </Text>
                <TouchableOpacity
                  style={styles.inspectorPickerButton}
                  onPress={() => openInspectorPicker('elec')}
                >
                  <Text
                    style={[
                      styles.inspectorPickerText,
                      !selectedElecInspector && styles.placeholderText,
                    ]}
                  >
                    {selectedElecInspector
                      ? `${selectedElecInspector.full_name}${selectedElecInspector.covering_for ? ` (Covering)` : ''}`
                      : 'Select electrical inspector...'}
                  </Text>
                  <Text style={styles.chevron}>▼</Text>
                </TouchableOpacity>
              </>
            )}
          </ScrollView>
        </View>
      </Modal>

      {/* AI Suggestion Modal */}
      <Modal visible={aiSuggestModalVisible} animationType="slide" presentationStyle="pageSheet">
        <View style={styles.modalContainer}>
          <View style={styles.modalHeader}>
            <TouchableOpacity onPress={() => { setAiSuggestModalVisible(false); setSelectedAssignment(null); }}>
              <Text style={styles.modalCancel}>{t('common.cancel', 'Cancel')}</Text>
            </TouchableOpacity>
            <Text style={styles.modalTitle}>🤖 AI Suggestion</Text>
            <View style={{ width: 50 }} />
          </View>

          <ScrollView style={styles.modalContent}>
            {selectedAssignment && (
              <View style={styles.equipmentInfo}>
                <Text style={styles.equipmentInfoTitle}>
                  {selectedAssignment.equipment?.name || `Equipment #${selectedAssignment.equipment_id}`}
                </Text>
                <Text style={styles.equipmentInfoDetail}>
                  {selectedAssignment.list_target_date} • {selectedAssignment.list_shift?.toUpperCase()} Shift
                </Text>
              </View>
            )}

            {aiSuggestQuery.isLoading ? (
              <View style={styles.loadingContainer}>
                <ActivityIndicator size="large" color="#9C27B0" />
                <Text style={styles.loadingText}>{t('workload.analyzing', 'Analyzing workload and availability...')}</Text>
              </View>
            ) : aiSuggestQuery.data ? (
              <>
                <Text style={styles.sectionTitle}>{t('assignments.recommended_team', 'Recommended Team')}</Text>
                <SuggestionCard
                  suggestion={aiSuggestQuery.data.recommended?.mechanical}
                  type="Mechanical"
                />
                <SuggestionCard
                  suggestion={aiSuggestQuery.data.recommended?.electrical}
                  type="Electrical"
                />

                <TouchableOpacity
                  style={[
                    styles.applyButton,
                    (!aiSuggestQuery.data.recommended?.mechanical || !aiSuggestQuery.data.recommended?.electrical) && styles.applyButtonDisabled,
                  ]}
                  onPress={handleApplyAISuggestion}
                  disabled={!aiSuggestQuery.data.recommended?.mechanical || !aiSuggestQuery.data.recommended?.electrical || assignMutation.isPending}
                >
                  {assignMutation.isPending ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <Text style={styles.applyButtonText}>⚡ Apply Recommendation</Text>
                  )}
                </TouchableOpacity>

                {(aiSuggestQuery.data.suggestions?.mechanical?.length > 1 || aiSuggestQuery.data.suggestions?.electrical?.length > 1) && (
                  <>
                    <Text style={[styles.sectionTitle, { marginTop: 24 }]}>{t('common.other_options', 'Other Options')}</Text>
                    {aiSuggestQuery.data.suggestions?.mechanical?.slice(1, 4).map((s: InspectorSuggestion) => (
                      <View key={s.id} style={styles.otherOption}>
                        <Text style={styles.otherOptionName}>{s.name}</Text>
                        <Text style={styles.otherOptionScore}>{s.match_score}%</Text>
                      </View>
                    ))}
                  </>
                )}
              </>
            ) : (
              <Text style={styles.errorText}>{t('ai.suggestions_failed', 'Failed to get AI suggestions')}</Text>
            )}
          </ScrollView>
        </View>
      </Modal>

      {/* Inspector Picker Modal */}
      <Modal
        visible={inspectorPickerVisible}
        animationType="slide"
        transparent
        onRequestClose={() => setInspectorPickerVisible(false)}
      >
        <View style={styles.pickerModalOverlay}>
          <View style={styles.pickerModalContent}>
            <View style={styles.pickerModalHeader}>
              <Text style={styles.pickerModalTitle}>
                {inspectorPickerType === 'mech' ? 'Mechanical Inspector' : 'Electrical Inspector'}
              </Text>
              <TouchableOpacity onPress={() => setInspectorPickerVisible(false)}>
                <Text style={styles.pickerModalClose}>✕</Text>
              </TouchableOpacity>
            </View>

            <FlatList
              data={currentPickerOptions}
              keyExtractor={(item) => String(item.id)}
              renderItem={({ item }) => {
                const isOnShift = (item as any).isOnShift;
                const isOffShift = !isOnShift && !item.isOnLeave;
                return (
                  <TouchableOpacity
                    style={[styles.inspectorOption, item.isOnLeave && styles.inspectorOptionDisabled]}
                    onPress={() => selectInspector(item)}
                  >
                    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
                      <View style={{
                        width: 8, height: 8, borderRadius: 4, marginRight: 8,
                        backgroundColor: item.isOnLeave ? '#F44336' : isOnShift ? '#4CAF50' : '#9E9E9E',
                      }} />
                      <Text
                        style={[
                          styles.inspectorOptionName,
                          item.covering_for && styles.inspectorCovering,
                          item.isOnLeave && styles.inspectorOnLeave,
                          isOffShift && { color: '#757575' },
                        ]}
                      >
                        {item.full_name}
                      </Text>
                    </View>
                    <Text style={styles.inspectorOptionDetail}>
                      {item.covering_for
                        ? `Covering ${item.covering_for.full_name}`
                        : item.isOnLeave
                          ? 'On Leave'
                          : isOnShift
                            ? ((item as any).isStandby ? `On Shift · ${t('roster_code.standby', 'Standby')}` : 'On Shift')
                            : 'Off Shift'}
                    </Text>
                  </TouchableOpacity>
                );
              }}
              ListEmptyComponent={
                <Text style={styles.noInspectorsText}>
                  No inspectors available for this specialization.
                </Text>
              }
              style={styles.inspectorList}
            />
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f5f5f5' },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: '#f5f5f5' },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 16,
    paddingBottom: 8,
  },
  title: { fontSize: 22, fontWeight: 'bold', color: '#212121' },
  addButton: {
    backgroundColor: '#1976D2',
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 20,
  },
  addButtonText: { color: '#fff', fontWeight: '600', fontSize: 14 },
  statsRow: { flexDirection: 'row', paddingHorizontal: 12, paddingVertical: 6, flexWrap: 'wrap', gap: 6 },
  statCard: {
    backgroundColor: '#fff',
    borderRadius: 8,
    paddingVertical: 6,
    paddingHorizontal: 10,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    boxShadow: '0px 1px 2px rgba(0, 0, 0, 0.05)',
    elevation: 1,
  },
  statValue: { fontSize: 16, fontWeight: 'bold' },
  statLabel: { fontSize: 12, color: '#757575' },
  bulkButton: {
    backgroundColor: '#9C27B0',
    marginHorizontal: 16,
    marginVertical: 8,
    paddingVertical: 12,
    borderRadius: 8,
    alignItems: 'center',
  },
  bulkButtonText: { color: '#fff', fontWeight: '600', fontSize: 14 },
  listContent: { paddingHorizontal: 16, paddingTop: 4, paddingBottom: 32 },
  card: {
    backgroundColor: '#fff',
    borderRadius: 12,
    padding: 16,
    marginBottom: 12,
    boxShadow: '0px 1px 4px rgba(0, 0, 0, 0.08)',
    elevation: 2,
  },
  cardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 10,
  },
  badgeRow: { flexDirection: 'row', gap: 6 },
  dateText: { fontSize: 12, color: '#757575' },
  equipmentName: { fontSize: 16, fontWeight: '700', color: '#212121', marginBottom: 8 },
  cardInfoRow: { flexDirection: 'row', marginBottom: 4 },
  cardLabel: { fontSize: 13, color: '#757575' },
  cardValue: { fontSize: 13, color: '#424242', fontWeight: '500', flex: 1 },
  pendingText: { fontSize: 12, color: '#FF5722', marginTop: 4, fontStyle: 'italic' },
  inspectorsSection: {
    marginTop: 10,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: '#E0E0E0',
  },
  inspectorRow: { flexDirection: 'row', marginBottom: 4 },
  inspectorLabel: { fontSize: 13, color: '#757575', width: 50 },
  inspectorValue: { fontSize: 13, color: '#424242', fontWeight: '500', flex: 1 },
  cardActions: { flexDirection: 'row', gap: 8, marginTop: 12 },
  assignButton: {
    flex: 1,
    backgroundColor: '#1976D2',
    paddingVertical: 10,
    borderRadius: 8,
    alignItems: 'center',
  },
  assignButtonDisabled: { backgroundColor: '#BDBDBD' },
  assignButtonText: { color: '#fff', fontWeight: '600', fontSize: 14 },
  assignButtonTextDisabled: { color: '#757575' },
  aiButton: {
    backgroundColor: '#9C27B0',
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: 8,
    alignItems: 'center',
  },
  aiButtonText: { color: '#fff', fontWeight: '600', fontSize: 14 },
  badge: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12 },
  badgeText: { fontSize: 11, fontWeight: '600', color: '#fff', textTransform: 'capitalize' },
  emptyContainer: { paddingTop: 60, alignItems: 'center' },
  emptyText: { fontSize: 15, color: '#757575', textAlign: 'center', paddingHorizontal: 32 },
  modalContainer: { flex: 1, backgroundColor: '#f5f5f5', paddingTop: Platform.OS === 'android' ? (StatusBar.currentHeight ?? 24) : 0 },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 16,
    backgroundColor: '#fff',
    borderBottomWidth: 1,
    borderBottomColor: '#e0e0e0',
  },
  modalCancel: { fontSize: 16, color: '#757575' },
  modalTitle: { fontSize: 17, fontWeight: '600', color: '#212121' },
  modalSave: { fontSize: 16, color: '#1976D2', fontWeight: '600' },
  modalContent: { padding: 16 },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: '#424242', marginBottom: 6, marginTop: 16 },
  dateInput: {
    backgroundColor: '#fff',
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#E0E0E0',
    fontSize: 15,
    color: '#212121',
  },
  shiftRow: { flexDirection: 'row', gap: 12, marginTop: 8 },
  shiftButton: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#BDBDBD',
    alignItems: 'center',
    backgroundColor: '#fff',
  },
  shiftButtonActive: { backgroundColor: '#FFC107', borderColor: '#FFC107' },
  shiftButtonActiveNight: { backgroundColor: '#3F51B5', borderColor: '#3F51B5' },
  shiftButtonText: { fontSize: 14, fontWeight: '600', color: '#616161' },
  shiftButtonTextActive: { color: '#fff' },
  equipmentInfo: {
    backgroundColor: '#E3F2FD',
    padding: 14,
    borderRadius: 10,
    marginBottom: 8,
  },
  equipmentInfoTitle: { fontSize: 16, fontWeight: '700', color: '#1976D2', marginBottom: 4 },
  equipmentInfoDetail: { fontSize: 13, color: '#424242' },
  loadingContainer: { alignItems: 'center', paddingVertical: 40 },
  loadingText: { fontSize: 14, color: '#757575', marginTop: 12 },
  inspectorPickerButton: {
    backgroundColor: '#fff',
    paddingVertical: 14,
    paddingHorizontal: 16,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#E0E0E0',
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  inspectorPickerText: { fontSize: 15, color: '#212121', flex: 1 },
  placeholderText: { color: '#999' },
  chevron: { fontSize: 12, color: '#757575', marginLeft: 8 },
  sectionTitle: { fontSize: 16, fontWeight: '600', color: '#212121', marginBottom: 12, marginTop: 8 },
  suggestionCard: {
    backgroundColor: '#fff',
    borderRadius: 10,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: '#E0E0E0',
  },
  suggestionHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 },
  suggestionType: { fontSize: 12, fontWeight: '600', color: '#757575', textTransform: 'uppercase' },
  suggestionEmpty: { fontSize: 14, color: '#999', fontStyle: 'italic' },
  suggestionName: { fontSize: 16, fontWeight: '600', color: '#212121' },
  suggestionDetail: { fontSize: 13, color: '#757575', marginTop: 4 },
  scoreBox: { paddingHorizontal: 8, paddingVertical: 4, borderRadius: 12 },
  scoreText: { fontSize: 12, fontWeight: '700', color: '#fff' },
  applyButton: {
    backgroundColor: '#4CAF50',
    paddingVertical: 14,
    borderRadius: 8,
    alignItems: 'center',
    marginTop: 16,
  },
  applyButtonDisabled: { backgroundColor: '#BDBDBD' },
  applyButtonText: { color: '#fff', fontWeight: '600', fontSize: 15 },
  otherOption: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#f0f0f0',
  },
  otherOptionName: { fontSize: 14, color: '#424242' },
  otherOptionScore: { fontSize: 14, fontWeight: '600', color: '#757575' },
  errorText: { fontSize: 14, color: '#E53935', textAlign: 'center', padding: 20 },
  pickerModalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.5)',
    justifyContent: 'flex-end',
  },
  pickerModalContent: {
    backgroundColor: '#fff',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    maxHeight: '70%',
  },
  pickerModalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: 16,
    borderBottomWidth: 1,
    borderBottomColor: '#E0E0E0',
  },
  pickerModalTitle: { fontSize: 17, fontWeight: '600', color: '#212121' },
  pickerModalClose: { fontSize: 20, color: '#757575', paddingHorizontal: 8 },
  inspectorList: { padding: 8 },
  inspectorOption: {
    padding: 14,
    backgroundColor: '#f5f5f5',
    borderRadius: 8,
    marginBottom: 8,
  },
  inspectorOptionDisabled: { opacity: 0.5 },
  inspectorOptionName: { fontSize: 15, fontWeight: '600', color: '#212121' },
  inspectorCovering: { color: '#4CAF50' },
  inspectorOnLeave: { color: '#F44336' },
  inspectorOptionDetail: { fontSize: 13, color: '#757575', marginTop: 2 },
  noInspectorsText: {
    fontSize: 14,
    color: '#757575',
    textAlign: 'center',
    padding: 24,
  },
  // Tab Bar Styles
  tabBar: {
    flexDirection: 'row',
    paddingHorizontal: 8,
    paddingVertical: 6,
    gap: 6,
  },
  tabItem: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 10,
    backgroundColor: '#E8E8E8',
    alignItems: 'center',
  },
  tabItemActive: {
    backgroundColor: '#1976D2',
  },
  tabText: {
    fontSize: 13,
    color: '#616161',
    fontWeight: '600',
  },
  tabTextActive: {
    color: '#fff',
    fontWeight: '700',
  },
  // Selection Mode Styles
  selectionBar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    backgroundColor: '#E3F2FD',
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  selectionText: {
    fontSize: 14,
    color: '#1976D2',
    fontWeight: '500',
  },
  selectionDoneButton: {
    backgroundColor: '#1976D2',
    paddingHorizontal: 16,
    paddingVertical: 6,
    borderRadius: 16,
  },
  selectionDoneText: {
    color: '#fff',
    fontSize: 13,
    fontWeight: '600',
  },
  selectedCard: {
    backgroundColor: '#E3F2FD',
    borderRadius: 12,
    marginHorizontal: 16,
    marginBottom: 4,
  },
  checkboxContainer: {
    position: 'absolute',
    top: 12,
    right: 12,
    zIndex: 10,
  },
  checkbox: {
    width: 24,
    height: 24,
    borderRadius: 12,
    borderWidth: 2,
    borderColor: '#BDBDBD',
    backgroundColor: '#fff',
    justifyContent: 'center',
    alignItems: 'center',
  },
  checkboxChecked: {
    borderColor: '#1976D2',
    backgroundColor: '#1976D2',
  },
  checkmark: {
    color: '#fff',
    fontSize: 14,
    fontWeight: 'bold',
  },
});

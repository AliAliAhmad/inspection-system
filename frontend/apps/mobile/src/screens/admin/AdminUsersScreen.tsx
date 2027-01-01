import React, { useState, useCallback } from 'react';
import {
  View,
  Text,
  FlatList,
  TouchableOpacity,
  TextInput,
  StyleSheet,
  ActivityIndicator,
  RefreshControl,
  Alert,
  Modal,
  ScrollView,
  Switch,
} from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import * as DocumentPicker from 'expo-document-picker';
import { usersApi } from '@inspection/shared';
import type { User, UserRole, ImportResult, ImportLog, RoleSwapLog } from '@inspection/shared';
import { usePagedList } from '../../hooks/usePagedList';
import { useDebouncedValue } from '../../hooks/useDebouncedValue';
import KeyboardLift from '../../components/common/KeyboardLift';

type RoleFilter = UserRole | 'all';
const ROLE_FILTERS: RoleFilter[] = ['all', 'admin', 'inspector', 'specialist', 'engineer', 'quality_engineer', 'maintenance'];

const ROLE_COLORS: Record<UserRole, string> = {
  admin: '#E53935',
  inspector: '#1976D2',
  specialist: '#FF9800',
  engineer: '#4CAF50',
  quality_engineer: '#7B1FA2',
  maintenance: '#795548',
};

const ROLE_OPTIONS: UserRole[] = ['admin', 'inspector', 'specialist', 'engineer', 'quality_engineer', 'maintenance'];
const SHIFT_OPTIONS = ['day', 'night'];
const LANGUAGE_OPTIONS = ['en', 'ar'];
const SPECIALIZATION_OPTIONS = ['mechanical', 'electrical'];

export default function AdminUsersScreen() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState<RoleFilter>('all');

  // Edit modal state
  const [editModalVisible, setEditModalVisible] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [editForm, setEditForm] = useState({
    full_name: '',
    email: '',
    role: '' as UserRole,
    specialization: '',
    shift: '',
    language: '',
    is_active: true,
    // A NEW password, set by the admin. Empty = unchanged. A password can never
    // be read back (it is stored hashed), so this is how someone gets back in.
    password: '',
  });

  // Create modal state
  const [createModalVisible, setCreateModalVisible] = useState(false);
  const [createForm, setCreateForm] = useState({
    email: '',
    password: '',
    full_name: '',
    employee_id: '',
    role: 'inspector' as UserRole,
    specialization: '',
    shift: 'day',
    language: 'en',
  });

  // Import state
  const [importResult, setImportResult] = useState<ImportResult | null>(null);
  const [importHistoryVisible, setImportHistoryVisible] = useState(false);
  const [importing, setImporting] = useState(false);

  // Swap history state
  const [swapHistoryVisible, setSwapHistoryVisible] = useState(false);
  const [swapHistoryUser, setSwapHistoryUser] = useState<User | null>(null);

  // Paging lives under `pagination` in the response; the old read of a
  // top-level total_pages was always undefined, so load-more never fired.
  const debouncedSearch = useDebouncedValue(search.trim().normalize('NFC'));
  const usersList = usePagedList<User>({
    queryKey: ['users', 'admin-list', roleFilter, debouncedSearch],
    fetchPage: (page) =>
      usersApi.list({
        ...(roleFilter !== 'all' && { role: roleFilter }),
        ...(debouncedSearch && { search: debouncedSearch }),
        page,
        per_page: 20,
      } as any),
  });
  const { items: users, isLoading, isError, refetch, isRefreshing: isRefetching } = usersList;

  const createMutation = useMutation({
    mutationFn: (payload: any) => usersApi.create(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] });
      setCreateModalVisible(false);
      resetCreateForm();
      Alert.alert(t('common.success', 'Success'), t('users.created', 'User created successfully.'));
    },
    onError: () => {
      Alert.alert(t('common.error', 'Error'), t('users.create_failed', 'Failed to create user.'));
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ userId, payload }: { userId: number; payload: any }) =>
      usersApi.update(userId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] });
      setEditModalVisible(false);
      setEditingUser(null);
      Alert.alert(t('common.success', 'Success'), t('users.updated', 'User updated successfully.'));
    },
    onError: (err: any) => {
      Alert.alert(t('common.error', 'Error'),
        err?.response?.data?.message || t('users.update_failed', 'Failed to update user.'));
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (userId: number) => usersApi.remove(userId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] });
      Alert.alert(t('common.success', 'Success'), t('users.deleted', 'User deleted successfully.'));
    },
    onError: () => {
      Alert.alert(t('common.error', 'Error'), t('users.delete_failed', 'Failed to delete user.'));
    },
  });

  // Import mutation
  const importMutation = useMutation({
    mutationFn: (file: File) => usersApi.import(file),
    onSuccess: (response) => {
      const result = response.data.data as ImportResult;
      if (result) {
        setImportResult(result);
        Alert.alert(
          t('common.success', 'Success'),
          t('users.importSuccess', 'Created: {{created}}, Updated: {{updated}}, Failed: {{failed}}', {
            created: result.created.length,
            updated: result.updated.length,
            failed: result.failed.length,
          })
        );
      }
      queryClient.invalidateQueries({ queryKey: ['users'] });
      setImporting(false);
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.message || err?.message || 'Import failed';
      Alert.alert(t('common.error', 'Error'), msg);
      setImporting(false);
    },
  });

  // Swap roles mutation
  const swapRolesMutation = useMutation({
    mutationFn: (userId: number) => usersApi.swapRoles(userId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['users'] });
      Alert.alert(t('common.success', 'Success'), t('users.swapSuccess', 'Roles swapped successfully'));
    },
    onError: (err: any) => {
      const msg = err?.response?.data?.message || err?.message || 'Swap failed';
      Alert.alert(t('common.error', 'Error'), msg);
    },
  });

  // Import history query
  const { data: importHistoryData, isLoading: importHistoryLoading } = useQuery({
    queryKey: ['users-import-history'],
    queryFn: () => usersApi.getImportHistory(),
    enabled: importHistoryVisible,
  });

  // Swap history query
  const { data: swapHistoryData, isLoading: swapHistoryLoading } = useQuery({
    queryKey: ['users-swap-history', swapHistoryUser?.id],
    queryFn: () => usersApi.getSwapHistory(swapHistoryUser!.id),
    enabled: swapHistoryVisible && !!swapHistoryUser,
  });

  const handleImport = async () => {
    try {
      const result = await DocumentPicker.getDocumentAsync({
        type: [
          'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          'application/vnd.ms-excel',
        ],
        copyToCacheDirectory: true,
      });

      if (!result.canceled && result.assets && result.assets.length > 0) {
        const asset = result.assets[0];
        setImporting(true);
        // React Native FormData format - pass uri/type/name object directly
        const fileData = {
          uri: asset.uri,
          type: asset.mimeType || 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          name: asset.name || 'import.xlsx',
        };
        importMutation.mutate(fileData as any);
      }
    } catch (error) {
      Alert.alert(t('common.error', 'Error'), t('users.importPickError', 'Failed to pick file'));
    }
  };

  const handleSwapRoles = (user: User) => {
    if (!user.minor_role) {
      Alert.alert(t('common.error', 'Error'), t('users.noMinorRole', 'User has no minor role to swap'));
      return;
    }
    Alert.alert(
      t('users.swapRoles', 'Swap Roles'),
      t('users.swapConfirm', 'Swap {{major}} to {{minor}}?', {
        major: user.role.replace('_', ' '),
        minor: user.minor_role.replace('_', ' '),
      }),
      [
        { text: t('common.cancel', 'Cancel'), style: 'cancel' },
        { text: t('common.confirm', 'Confirm'), onPress: () => swapRolesMutation.mutate(user.id) },
      ]
    );
  };

  const handleDelete = (user: User) => {
    Alert.alert(
      t('users.delete_confirm_title', 'Delete User'),
      t('users.delete_confirm_message', { name: user.full_name, defaultValue: 'Are you sure you want to delete {{name}}?' }),
      [
        { text: t('common.cancel', 'Cancel'), style: 'cancel' },
        {
          text: t('common.delete', 'Delete'),
          style: 'destructive',
          onPress: () => deleteMutation.mutate(user.id),
        },
      ]
    );
  };

  const resetCreateForm = () => {
    setCreateForm({
      email: '',
      password: '',
      full_name: '',
      employee_id: '',
      role: 'inspector',
      specialization: '',
      shift: 'day',
      language: 'en',
    });
  };

  const openEditModal = (user: User) => {
    setEditingUser(user);
    setEditForm({
      full_name: user.full_name ?? '',
      email: user.email ?? '',
      role: user.role as UserRole,
      specialization: user.specialization ?? '',
      shift: user.shift ?? '',
      language: user.language ?? 'en',
      is_active: user.is_active !== false,
      password: '',
    });
    setEditModalVisible(true);
  };

  const handleCreate = () => {
    if (!createForm.email || !createForm.password || !createForm.full_name || !createForm.employee_id) {
      Alert.alert(t('common.error', 'Error'), t('common.fill_all_fields', 'Please fill in all required fields.'));
      return;
    }
    createMutation.mutate({
      email: createForm.email,
      password: createForm.password,
      full_name: createForm.full_name,
      employee_id: createForm.employee_id,
      role: createForm.role,
      ...(createForm.specialization && { specialization: createForm.specialization }),
      ...(createForm.shift && { shift: createForm.shift }),
      ...(createForm.language && { language: createForm.language }),
    });
  };

  const handleUpdate = () => {
    if (!editingUser) return;
    if (editForm.password && editForm.password.length < 6) {
      Alert.alert(t('common.error', 'Error'), t('users.password_min', 'At least 6 characters'));
      return;
    }
    updateMutation.mutate({
      userId: editingUser.id,
      payload: {
        full_name: editForm.full_name,
        email: editForm.email,
        role: editForm.role,
        specialization: editForm.specialization || undefined,
        shift: editForm.shift || undefined,
        language: editForm.language || undefined,
        is_active: editForm.is_active,
        ...(editForm.password ? { password: editForm.password } : {}),
      },
    });
  };

  const handleLoadMore = usersList.loadMore;

  const renderRoleFilterChips = () => (
    <ScrollView
      horizontal
      showsHorizontalScrollIndicator={false}
      style={styles.filterScroll}
      contentContainerStyle={styles.filterRow}
    >
      {ROLE_FILTERS.map((role) => (
        <TouchableOpacity
          key={role}
          style={[styles.filterChip, roleFilter === role && styles.filterChipActive]}
          onPress={() => { setRoleFilter(role); }}
        >
          <Text style={[styles.filterChipText, roleFilter === role && styles.filterChipTextActive]}>
            {role === 'all' ? t('common.all', 'All') : t(`roles.${role}`, role)}
          </Text>
        </TouchableOpacity>
      ))}
    </ScrollView>
  );

  const renderUserCard = useCallback(({ item }: { item: User }) => {
    const roleColor = ROLE_COLORS[item.role as UserRole] ?? '#757575';
    const isActive = item.is_active !== false;

    return (
      <View style={styles.card}>
        <TouchableOpacity
          onPress={() => openEditModal(item)}
          activeOpacity={0.7}
        >
          <View style={styles.cardHeader}>
            <View style={styles.nameRow}>
              <View style={[styles.activeDot, { backgroundColor: isActive ? '#4CAF50' : '#E53935' }]} />
              <Text style={styles.fullName} numberOfLines={1}>{item.full_name}</Text>
            </View>
            <View style={[styles.roleBadge, { backgroundColor: roleColor }]}>
              <Text style={styles.roleBadgeText}>{t(`roles.${item.role}`, item.role)}</Text>
            </View>
          </View>

          <Text style={styles.emailText}>{item.email}</Text>
          {item.employee_id ? (
            <Text style={styles.detailText}>
              {t('users.employee_id', 'Employee ID')}: {item.employee_id}
            </Text>
          ) : null}
          {item.specialization ? (
            <Text style={styles.detailText}>
              {t('users.specialization', 'Specialization')}: {item.specialization}
            </Text>
          ) : null}
          {item.shift ? (
            <Text style={styles.detailText}>
              {t('users.shift', 'Shift')}: {item.shift}
            </Text>
          ) : null}
        </TouchableOpacity>

        <View style={styles.cardActions}>
          <TouchableOpacity
            style={styles.editButton}
            onPress={() => openEditModal(item)}
          >
            <Text style={styles.editButtonText}>{t('common.edit', 'Edit')}</Text>
          </TouchableOpacity>
          {item.minor_role && (
            <TouchableOpacity
              style={styles.swapButton}
              onPress={() => handleSwapRoles(item)}
            >
              <Text style={styles.swapButtonText}>{t('users.swap', 'Swap')}</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity
            style={styles.swapHistoryButton}
            onPress={() => {
              setSwapHistoryUser(item);
              setSwapHistoryVisible(true);
            }}
          >
            <Text style={styles.swapHistoryButtonText}>{t('users.swapHistory', 'Swap Hist')}</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.deleteButton}
            onPress={() => handleDelete(item)}
          >
            <Text style={styles.deleteButtonText}>{t('common.delete', 'Delete')}</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  }, [t]);

  const renderEmpty = () => {
    if (isLoading) return null;
    return (
      <View style={styles.emptyContainer}>
        <Text style={styles.emptyTitle}>{t('users.no_users', 'No Users Found')}</Text>
        <Text style={styles.emptySubtitle}>
          {t('users.no_users_message', 'Try adjusting your search or filters.')}
        </Text>
      </View>
    );
  };

  if (isLoading) {
    return (
      <View style={styles.centered}>
        <ActivityIndicator size="large" color="#1976D2" />
      </View>
    );
  }

  if (isError) {
    return (
      <View style={styles.centered}>
        <Text style={styles.errorText}>{t('common.error', 'Error')}</Text>
        <TouchableOpacity style={styles.retryButton} onPress={() => refetch()}>
          <Text style={styles.retryButtonText}>{t('common.retry', 'Retry')}</Text>
        </TouchableOpacity>
      </View>
    );
  }

  return (
    <View style={styles.container} testID="admin-users-screen">
      <View style={styles.headerRow}>
        <Text style={styles.title}>{t('nav.users', 'Users')}</Text>
        <View style={styles.headerButtons}>
          <TouchableOpacity
            style={styles.importButton}
            onPress={handleImport}
            disabled={importing}
          >
            {importing ? (
              <ActivityIndicator size="small" color="#1976D2" />
            ) : (
              <Text style={styles.importButtonText}>{t('users.import', 'Import')}</Text>
            )}
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.historyButton}
            onPress={() => setImportHistoryVisible(true)}
          >
            <Text style={styles.historyButtonText}>{t('users.history', 'History')}</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.addButton}
            onPress={() => setCreateModalVisible(true)}
          >
            <Text style={styles.addButtonText}>+</Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* Search */}
      <View style={styles.searchContainer}>
        <TextInput
          style={styles.searchInput}
          value={search}
          onChangeText={setSearch}
          placeholder={t('common.search', 'Search...')}
          placeholderTextColor="#999"
        />
      </View>

      {renderRoleFilterChips()}

      <FlatList
        data={users}
        keyExtractor={(item) => String(item.id)}
        renderItem={renderUserCard}
        contentContainerStyle={users.length === 0 ? styles.emptyListContainer : styles.listContent}
        ListEmptyComponent={renderEmpty}
        refreshControl={
          <RefreshControl refreshing={isRefetching} onRefresh={() => { refetch(); }} />
        }
        onEndReached={handleLoadMore}
        onEndReachedThreshold={0.3}
        ListFooterComponent={
          usersList.isFetchingNextPage ? (
            <ActivityIndicator size="small" color="#1976D2" style={{ paddingVertical: 16 }} />
          ) : null
        }
      />

      {/* Edit User Modal */}
      <Modal visible={editModalVisible} animationType="slide" transparent onRequestClose={() => setEditModalVisible(false)}>
        <KeyboardLift style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <ScrollView keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
              <Text style={styles.modalTitle}>{t('users.edit_user', 'Edit User')}</Text>

              <Text style={styles.fieldLabel}>{t('users.full_name', 'Full Name')}</Text>
              <TextInput
                style={styles.input}
                value={editForm.full_name}
                onChangeText={(v) => setEditForm((p) => ({ ...p, full_name: v }))}
              />

              <Text style={styles.fieldLabel}>{t('users.email', 'Email')}</Text>
              <TextInput
                style={styles.input}
                value={editForm.email}
                onChangeText={(v) => setEditForm((p) => ({ ...p, email: v }))}
                keyboardType="email-address"
                autoCapitalize="none"
              />

              <Text style={styles.fieldLabel}>{t('users.new_password', 'New Password')}</Text>
              <TextInput
                testID="edit-user-new-password"
                style={styles.input}
                value={editForm.password}
                onChangeText={(v) => setEditForm((p) => ({ ...p, password: v }))}
                secureTextEntry
                autoCapitalize="none"
                autoCorrect={false}
                autoComplete="new-password"
                textContentType="newPassword"
                placeholder={t('users.new_password_hint', 'Leave empty to keep the current password')}
              />

              <Text style={styles.fieldLabel}>{t('users.role', 'Role')}</Text>
              <View style={styles.chipRow}>
                {ROLE_OPTIONS.map((r) => (
                  <TouchableOpacity
                    key={r}
                    style={[styles.roleChip, editForm.role === r && { backgroundColor: ROLE_COLORS[r] }]}
                    onPress={() => setEditForm((p) => ({ ...p, role: r }))}
                  >
                    <Text style={[styles.roleChipText, editForm.role === r && styles.roleChipTextActive]}>
                      {t(`roles.${r}`, r)}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.fieldLabel}>{t('users.specialization', 'Specialization')}</Text>
              <View style={styles.chipRow}>
                {SPECIALIZATION_OPTIONS.map((s) => (
                  <TouchableOpacity
                    key={s}
                    style={[
                      styles.specChip,
                      editForm.specialization === s && styles.specChipActive,
                    ]}
                    onPress={() => setEditForm((p) => ({ ...p, specialization: p.specialization === s ? '' : s }))}
                  >
                    <Text style={[styles.specChipText, editForm.specialization === s && styles.specChipTextActive]}>
                      {t(`users.${s}`, s)}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.fieldLabel}>{t('users.shift', 'Shift')}</Text>
              <View style={styles.chipRow}>
                {SHIFT_OPTIONS.map((s) => (
                  <TouchableOpacity
                    key={s}
                    style={[styles.shiftChip, editForm.shift === s && styles.shiftChipActive]}
                    onPress={() => setEditForm((p) => ({ ...p, shift: s }))}
                  >
                    <Text style={[styles.shiftChipText, editForm.shift === s && styles.shiftChipTextActive]}>
                      {t(`shifts.${s}`, s)}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.fieldLabel}>{t('users.language', 'Language')}</Text>
              <View style={styles.chipRow}>
                {LANGUAGE_OPTIONS.map((l) => (
                  <TouchableOpacity
                    key={l}
                    style={[styles.langChip, editForm.language === l && styles.langChipActive]}
                    onPress={() => setEditForm((p) => ({ ...p, language: l }))}
                  >
                    <Text style={[styles.langChipText, editForm.language === l && styles.langChipTextActive]}>
                      {l === 'en' ? 'English' : 'Arabic'}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <View style={styles.switchRow}>
                <Text style={styles.fieldLabel}>{t('users.active', 'Active')}</Text>
                <Switch
                  value={editForm.is_active}
                  onValueChange={(v) => setEditForm((p) => ({ ...p, is_active: v }))}
                  trackColor={{ false: '#ccc', true: '#81C784' }}
                  thumbColor={editForm.is_active ? '#4CAF50' : '#f4f3f4'}
                />
              </View>

              <View style={styles.modalButtons}>
                <TouchableOpacity style={styles.cancelButton} onPress={() => setEditModalVisible(false)}>
                  <Text style={styles.cancelButtonText}>{t('common.cancel', 'Cancel')}</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.submitButton, updateMutation.isPending && styles.disabledButton]}
                  onPress={handleUpdate}
                  disabled={updateMutation.isPending}
                >
                  {updateMutation.isPending ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <Text style={styles.submitButtonText}>{t('common.save', 'Save')}</Text>
                  )}
                </TouchableOpacity>
              </View>
            </ScrollView>
          </View>
        </KeyboardLift>
      </Modal>

      {/* Create User Modal */}
      <Modal visible={createModalVisible} animationType="slide" transparent onRequestClose={() => setCreateModalVisible(false)}>
        <KeyboardLift style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <ScrollView keyboardShouldPersistTaps="handled" showsVerticalScrollIndicator={false}>
              <Text style={styles.modalTitle}>{t('users.add_user', 'Add User')}</Text>

              <Text style={styles.fieldLabel}>{t('users.full_name', 'Full Name')} *</Text>
              <TextInput
                style={styles.input}
                value={createForm.full_name}
                onChangeText={(v) => setCreateForm((p) => ({ ...p, full_name: v }))}
              />

              <Text style={styles.fieldLabel}>{t('users.email', 'Email')} *</Text>
              <TextInput
                style={styles.input}
                value={createForm.email}
                onChangeText={(v) => setCreateForm((p) => ({ ...p, email: v }))}
                keyboardType="email-address"
                autoCapitalize="none"
              />

              <Text style={styles.fieldLabel}>{t('users.password', 'Password')} *</Text>
              <TextInput
                style={styles.input}
                value={createForm.password}
                onChangeText={(v) => setCreateForm((p) => ({ ...p, password: v }))}
                secureTextEntry
              />

              <Text style={styles.fieldLabel}>{t('users.employee_id', 'Employee ID')} *</Text>
              <TextInput
                style={styles.input}
                value={createForm.employee_id}
                onChangeText={(v) => setCreateForm((p) => ({ ...p, employee_id: v }))}
              />

              <Text style={styles.fieldLabel}>{t('users.role', 'Role')}</Text>
              <View style={styles.chipRow}>
                {ROLE_OPTIONS.map((r) => (
                  <TouchableOpacity
                    key={r}
                    style={[styles.roleChip, createForm.role === r && { backgroundColor: ROLE_COLORS[r] }]}
                    onPress={() => setCreateForm((p) => ({ ...p, role: r }))}
                  >
                    <Text style={[styles.roleChipText, createForm.role === r && styles.roleChipTextActive]}>
                      {t(`roles.${r}`, r)}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.fieldLabel}>{t('users.specialization', 'Specialization')}</Text>
              <View style={styles.chipRow}>
                {SPECIALIZATION_OPTIONS.map((s) => (
                  <TouchableOpacity
                    key={s}
                    style={[
                      styles.specChip,
                      createForm.specialization === s && styles.specChipActive,
                    ]}
                    onPress={() => setCreateForm((p) => ({ ...p, specialization: p.specialization === s ? '' : s }))}
                  >
                    <Text style={[styles.specChipText, createForm.specialization === s && styles.specChipTextActive]}>
                      {t(`users.${s}`, s)}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.fieldLabel}>{t('users.shift', 'Shift')}</Text>
              <View style={styles.chipRow}>
                {SHIFT_OPTIONS.map((s) => (
                  <TouchableOpacity
                    key={s}
                    style={[styles.shiftChip, createForm.shift === s && styles.shiftChipActive]}
                    onPress={() => setCreateForm((p) => ({ ...p, shift: s }))}
                  >
                    <Text style={[styles.shiftChipText, createForm.shift === s && styles.shiftChipTextActive]}>
                      {t(`shifts.${s}`, s)}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.fieldLabel}>{t('users.language', 'Language')}</Text>
              <View style={styles.chipRow}>
                {LANGUAGE_OPTIONS.map((l) => (
                  <TouchableOpacity
                    key={l}
                    style={[styles.langChip, createForm.language === l && styles.langChipActive]}
                    onPress={() => setCreateForm((p) => ({ ...p, language: l }))}
                  >
                    <Text style={[styles.langChipText, createForm.language === l && styles.langChipTextActive]}>
                      {l === 'en' ? 'English' : 'Arabic'}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <View style={styles.modalButtons}>
                <TouchableOpacity
                  style={styles.cancelButton}
                  onPress={() => { setCreateModalVisible(false); resetCreateForm(); }}
                >
                  <Text style={styles.cancelButtonText}>{t('common.cancel', 'Cancel')}</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.submitButton, createMutation.isPending && styles.disabledButton]}
                  onPress={handleCreate}
                  disabled={createMutation.isPending}
                >
                  {createMutation.isPending ? (
                    <ActivityIndicator size="small" color="#fff" />
                  ) : (
                    <Text style={styles.submitButtonText}>{t('common.create', 'Create')}</Text>
                  )}
                </TouchableOpacity>
              </View>
            </ScrollView>
          </View>
        </KeyboardLift>
      </Modal>

      {/* Import History Modal */}
      <Modal visible={importHistoryVisible} animationType="slide" transparent onRequestClose={() => setImportHistoryVisible(false)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>{t('users.importHistory', 'Import History')}</Text>
              <TouchableOpacity onPress={() => setImportHistoryVisible(false)}>
                <Text style={styles.closeButton}>{t('common.close', 'Close')}</Text>
              </TouchableOpacity>
            </View>
            {importHistoryLoading ? (
              <ActivityIndicator size="large" color="#1976D2" style={{ marginTop: 20 }} />
            ) : (
              <FlatList
                data={(importHistoryData?.data?.data || []) as ImportLog[]}
                keyExtractor={(item) => String(item.id)}
                renderItem={({ item }) => (
                  <View style={styles.historyCard}>
                    <Text style={styles.historyDate}>{new Date(item.created_at).toLocaleString()}</Text>
                    <Text style={styles.historyFile}>{item.file_name}</Text>
                    <View style={styles.historyStats}>
                      <Text style={styles.historyStatGreen}>+{item.created_count}</Text>
                      <Text style={styles.historyStatOrange}>~{item.updated_count}</Text>
                      <Text style={styles.historyStatRed}>✗{item.failed_count}</Text>
                    </View>
                  </View>
                )}
                ListEmptyComponent={
                  <Text style={styles.emptySubtitle}>{t('users.noImportHistory', 'No import history')}</Text>
                }
              />
            )}
          </View>
        </View>
      </Modal>

      {/* Swap History Modal */}
      <Modal visible={swapHistoryVisible} animationType="slide" transparent onRequestClose={() => setSwapHistoryVisible(false)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>{t('users.swapHistory', 'Swap History')}</Text>
              <TouchableOpacity onPress={() => { setSwapHistoryVisible(false); setSwapHistoryUser(null); }}>
                <Text style={styles.closeButton}>{t('common.close', 'Close')}</Text>
              </TouchableOpacity>
            </View>
            {swapHistoryUser && (
              <View style={styles.swapUserInfo}>
                <Text style={styles.swapUserName}>{swapHistoryUser.full_name}</Text>
                <View style={[styles.roleBadge, { backgroundColor: ROLE_COLORS[swapHistoryUser.role] }]}>
                  <Text style={styles.roleBadgeText}>{swapHistoryUser.role}</Text>
                </View>
              </View>
            )}
            {swapHistoryLoading ? (
              <ActivityIndicator size="large" color="#1976D2" style={{ marginTop: 20 }} />
            ) : (
              <FlatList
                data={(swapHistoryData?.data?.data || []) as RoleSwapLog[]}
                keyExtractor={(item) => String(item.id)}
                renderItem={({ item }) => (
                  <View style={styles.swapCard}>
                    <Text style={styles.swapDate}>{new Date(item.created_at).toLocaleString()}</Text>
                    <Text style={styles.swapChange}>
                      {item.old_role} → {item.new_role}
                    </Text>
                    <Text style={styles.swapAdmin}>By: {item.admin_name}</Text>
                  </View>
                )}
                ListEmptyComponent={
                  <Text style={styles.emptySubtitle}>{t('users.noSwapHistory', 'No swap history')}</Text>
                }
              />
            )}
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#f5f5f5' },
  centered: { flex: 1, justifyContent: 'center', alignItems: 'center', backgroundColor: '#f5f5f5' },
  headerRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingTop: 16,
    paddingBottom: 8,
  },
  headerButtons: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  title: { fontSize: 22, fontWeight: 'bold', color: '#212121' },
  importButton: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: '#E3F2FD',
    borderRadius: 8,
  },
  importButtonText: { color: '#1976D2', fontSize: 13, fontWeight: '600' },
  historyButton: {
    paddingHorizontal: 10,
    paddingVertical: 8,
    backgroundColor: '#F5F5F5',
    borderRadius: 8,
  },
  historyButtonText: { color: '#616161', fontSize: 13, fontWeight: '500' },
  addButton: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    backgroundColor: '#1976D2',
    borderRadius: 8,
  },
  addButtonText: { color: '#fff', fontSize: 14, fontWeight: '600' },
  searchContainer: { paddingHorizontal: 16, paddingBottom: 8 },
  searchInput: {
    backgroundColor: '#fff',
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 10,
    fontSize: 15,
    color: '#212121',
    borderWidth: 1,
    borderColor: '#e0e0e0',
  },
  filterScroll: { maxHeight: 50 },
  filterRow: {
    flexDirection: 'row',
    paddingHorizontal: 12,
    paddingVertical: 10,
    gap: 8,
  },
  filterChip: {
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: 20,
    backgroundColor: '#e8e8e8',
  },
  filterChipActive: { backgroundColor: '#1976D2' },
  filterChipText: { fontSize: 13, color: '#555', fontWeight: '500' },
  filterChipTextActive: { color: '#fff' },
  listContent: { padding: 12 },
  emptyListContainer: { flexGrow: 1 },
  card: {
    backgroundColor: '#fff',
    borderRadius: 12,
    padding: 16,
    marginBottom: 10,
    boxShadow: '0px 1px 3px rgba(0, 0, 0, 0.1)',
    elevation: 2,
  },
  cardHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  nameRow: { flexDirection: 'row', alignItems: 'center', flex: 1, marginRight: 8 },
  activeDot: { width: 10, height: 10, borderRadius: 5, marginRight: 8 },
  fullName: { fontSize: 16, fontWeight: '700', color: '#212121', flex: 1 },
  roleBadge: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 12 },
  roleBadgeText: { color: '#fff', fontSize: 11, fontWeight: '600', textTransform: 'capitalize' },
  emailText: { fontSize: 13, color: '#616161', marginBottom: 4 },
  detailText: { fontSize: 12, color: '#757575', marginBottom: 2 },
  cardActions: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 10,
    marginTop: 12,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: '#f0f0f0',
  },
  editButton: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    backgroundColor: '#E3F2FD',
    borderRadius: 6,
  },
  editButtonText: { color: '#1976D2', fontSize: 13, fontWeight: '600' },
  deleteButton: {
    paddingHorizontal: 16,
    paddingVertical: 8,
    backgroundColor: '#FFEBEE',
    borderRadius: 6,
  },
  deleteButtonText: { color: '#E53935', fontSize: 13, fontWeight: '600' },
  emptyContainer: { flex: 1, justifyContent: 'center', alignItems: 'center', paddingTop: 80 },
  emptyTitle: { fontSize: 18, fontWeight: '600', color: '#424242', marginBottom: 8 },
  emptySubtitle: { fontSize: 14, color: '#757575', textAlign: 'center' },
  errorText: { fontSize: 16, color: '#E53935', marginBottom: 12 },
  retryButton: { paddingHorizontal: 24, paddingVertical: 10, backgroundColor: '#1976D2', borderRadius: 8 },
  retryButtonText: { color: '#fff', fontWeight: '600' },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)', justifyContent: 'flex-end' },
  modalContent: {
    backgroundColor: '#fff',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    padding: 24,
    maxHeight: '90%',
  },
  modalTitle: { fontSize: 20, fontWeight: 'bold', color: '#212121', marginBottom: 16 },
  fieldLabel: { fontSize: 14, fontWeight: '600', color: '#424242', marginBottom: 8, marginTop: 12 },
  input: {
    borderWidth: 1,
    borderColor: '#ddd',
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: '#212121',
    backgroundColor: '#fafafa',
  },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  roleChip: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: '#e8e8e8',
  },
  roleChipText: { fontSize: 12, fontWeight: '500', color: '#555' },
  roleChipTextActive: { color: '#fff' },
  shiftChip: { paddingHorizontal: 16, paddingVertical: 8, borderRadius: 20, backgroundColor: '#e8e8e8' },
  shiftChipActive: { backgroundColor: '#1976D2' },
  shiftChipText: { fontSize: 13, fontWeight: '500', color: '#555' },
  shiftChipTextActive: { color: '#fff' },
  langChip: { paddingHorizontal: 16, paddingVertical: 8, borderRadius: 20, backgroundColor: '#e8e8e8' },
  langChipActive: { backgroundColor: '#1976D2' },
  langChipText: { fontSize: 13, fontWeight: '500', color: '#555' },
  langChipTextActive: { color: '#fff' },
  specChip: { paddingHorizontal: 16, paddingVertical: 8, borderRadius: 20, backgroundColor: '#e8e8e8' },
  specChipActive: { backgroundColor: '#4CAF50' },
  specChipText: { fontSize: 13, fontWeight: '500', color: '#555', textTransform: 'capitalize' },
  specChipTextActive: { color: '#fff' },
  switchRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 12,
  },
  modalButtons: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    marginTop: 24,
    gap: 12,
  },
  cancelButton: {
    paddingHorizontal: 20,
    paddingVertical: 12,
    borderRadius: 10,
    backgroundColor: '#e0e0e0',
  },
  cancelButtonText: { fontSize: 15, fontWeight: '600', color: '#424242' },
  submitButton: {
    paddingHorizontal: 24,
    paddingVertical: 12,
    borderRadius: 10,
    backgroundColor: '#1976D2',
    minWidth: 80,
    alignItems: 'center',
  },
  submitButtonText: { fontSize: 15, fontWeight: '600', color: '#fff' },
  disabledButton: { opacity: 0.6 },
  swapButton: {
    paddingHorizontal: 12,
    paddingVertical: 8,
    backgroundColor: '#FFF3E0',
    borderRadius: 6,
  },
  swapButtonText: { color: '#E65100', fontSize: 13, fontWeight: '600' },
  swapHistoryButton: {
    paddingHorizontal: 10,
    paddingVertical: 8,
    backgroundColor: '#F3E5F5',
    borderRadius: 6,
  },
  swapHistoryButtonText: { color: '#7B1FA2', fontSize: 12, fontWeight: '500' },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  closeButton: { color: '#1976D2', fontSize: 16, fontWeight: '600' },
  historyCard: {
    backgroundColor: '#F5F5F5',
    padding: 12,
    borderRadius: 8,
    marginBottom: 10,
  },
  historyDate: { fontSize: 13, color: '#616161', marginBottom: 4 },
  historyFile: { fontSize: 14, fontWeight: '600', color: '#212121', marginBottom: 6 },
  historyStats: { flexDirection: 'row', gap: 12 },
  historyStatGreen: { color: '#4CAF50', fontSize: 13, fontWeight: '600' },
  historyStatOrange: { color: '#FF9800', fontSize: 13, fontWeight: '600' },
  historyStatRed: { color: '#E53935', fontSize: 13, fontWeight: '600' },
  swapUserInfo: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 16,
    padding: 12,
    backgroundColor: '#F5F5F5',
    borderRadius: 8,
  },
  swapUserName: { fontSize: 16, fontWeight: '600', color: '#212121' },
  swapCard: {
    backgroundColor: '#F5F5F5',
    padding: 12,
    borderRadius: 8,
    marginBottom: 10,
  },
  swapDate: { fontSize: 12, color: '#616161', marginBottom: 4 },
  swapChange: { fontSize: 14, fontWeight: '600', color: '#212121', marginBottom: 4 },
  swapAdmin: { fontSize: 12, color: '#757575' },
});

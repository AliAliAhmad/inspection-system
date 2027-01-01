import React from 'react';
import { KeyboardAvoidingView, type ViewProps } from 'react-native';

/**
 * Extra room at the bottom of a pop-up that has a number box AND a letter box.
 * Android swaps to a taller keyboard between them without telling the app, and
 * the buttons ended half hidden.
 */
export const KEYBOARD_SWAP_ROOM = 56;

/**
 * Keeps its content above the keyboard (Ali, 2027-01-01: "the keyboard appear
 * and cover the writing area"). The Android app draws edge to edge, so the
 * system no longer shrinks a window for the keyboard: a sheet at the bottom of
 * a pop-up disappeared behind it, box and button both. 'padding' measures the
 * real overlap, so it adds nothing where the window did shrink.
 *
 * Use it as the OUTER view of every pop-up that has a typing box.
 */
export default function KeyboardLift({ enabled = true, ...props }: ViewProps & { enabled?: boolean }) {
  return <KeyboardAvoidingView behavior="padding" enabled={enabled} {...props} />;
}

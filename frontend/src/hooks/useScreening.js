import { useContext } from 'react';
import { ScreeningContext } from '../context/ScreeningContext';

export function useScreening() {
  const ctx = useContext(ScreeningContext);
  if (!ctx) throw new Error('useScreening must be used inside ScreeningProvider');
  return ctx;
}

import { createContext, useContext } from "react";

export type TimeRangeMinutes = 5 | 60 | 360 | 1440 | 10080 | 43200;

interface TimeRangeCtx {
  minutes: TimeRangeMinutes;
  setMinutes: (m: TimeRangeMinutes) => void;
}

export const TimeRangeContext = createContext<TimeRangeCtx>({
  minutes: 1440,
  setMinutes: () => {},
});

export function useTimeRange(): TimeRangeCtx {
  return useContext(TimeRangeContext);
}

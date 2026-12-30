export type Value = string | number | null | undefined;

/** "1 rack", "2 racks". */
export const amount = (n: Value, one: string, many: string) => `${n} ${Number(n) === 1 ? one : many}`;

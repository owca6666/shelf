// Minimal React typings so `npm run typecheck` needs no extra packages.
declare module "react" {
  export type ReactNode = any;
  export type CSSProperties = any;
  export interface SVGAttributes<T> { className?: string; "aria-hidden"?: any }
  export function useState<T>(initial: T | (() => T)): [T, (v: T | ((prev: T) => T)) => void];
  export function useState<T = undefined>(): [T | undefined, (v: T | undefined) => void];
  export function useEffect(fn: () => void | (() => void), deps?: any[]): void;
  export function useLayoutEffect(fn: () => void | (() => void), deps?: any[]): void;
  export function useMemo<T>(fn: () => T, deps: any[]): T;
  export function useCallback<T>(fn: T, deps: any[]): T;
  export function useRef<T = any>(initial?: T | null): { current: T };
  export function useId(): string;
  export function createContext<T>(v: T): any;
  export function useContext<T = any>(c: any): T;
  export const StrictMode: any;
}
declare module "react-dom/client" { export function createRoot(el: Element): { render(node: any): void }; }
declare module "react/jsx-runtime" { export const jsx: any; export const jsxs: any; export const Fragment: any; }
declare namespace JSX { interface IntrinsicElements { [name: string]: any } interface IntrinsicAttributes { key?: any } }

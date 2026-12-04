import { Component, Suspense } from "react";
import type { ErrorInfo, ReactNode } from "react";
import { AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

function Loading() {
  return (
    <div role="status" aria-busy="true" className="space-y-3 p-6">
      <span className="sr-only">Loading the page</span>
      <Skeleton className="h-8 w-48" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}

/** Shows a friendly message (never a stack trace) if a page fails to load or crashes. */
class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Page failed", error, info.componentStack);
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="mx-auto max-w-2xl p-6">
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-xl border border-danger/50 bg-danger/10 p-4 text-sm"
        >
          <AlertCircle className="size-4 shrink-0 text-danger" aria-hidden />
          <span className="flex-1">
            This page could not load. Check your connection, then reload.
          </span>
          <Button size="sm" variant="secondary" onClick={() => window.location.reload()}>
            Reload
          </Button>
        </div>
      </div>
    );
  }
}

/** Wraps lazily loaded pages: a loading state while the code downloads, a friendly error if it cannot. */
export function RouteBoundary({ children }: { children: ReactNode }) {
  return (
    <Boundary>
      <Suspense fallback={<Loading />}>{children}</Suspense>
    </Boundary>
  );
}

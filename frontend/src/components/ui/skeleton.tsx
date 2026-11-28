import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "animate-pulse motion-reduce:animate-none rounded-md bg-muted dark:bg-[#1C1C1C]",
        className
      )}
    />
  );
}

export interface LoadingSkeletonProps {
  className?: string;
  count?: number;
}

export function LoadingSkeleton({ className, count = 1 }: LoadingSkeletonProps) {
  if (count <= 1) {
    return <Skeleton className={className} />;
  }
  return (
    <div className="space-y-2.5">
      {Array.from({ length: count }).map((_, idx) => (
        <Skeleton key={idx} className={className} />
      ))}
    </div>
  );
}

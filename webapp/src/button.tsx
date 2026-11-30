// shadcn/ui Button composition: Radix Slot + CVA, kept locally editable.
import * as React from 'react';
import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import { clsx } from 'clsx';
import { twMerge } from 'tailwind-merge';
const variants = cva('inline-flex items-center justify-center gap-2 rounded-lg text-sm font-medium px-4 py-2 transition-colors disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-blue-500', { variants: { variant: { default: 'bg-blue-600 text-white hover:bg-blue-700', outline: 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50' } }, defaultVariants: { variant: 'default' } });
export function Button({ className, variant, asChild = false, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof variants> & {
    asChild?: boolean;
}) { const Comp = asChild ? Slot : 'button'; return <Comp className={twMerge(clsx(variants({ variant }), className))} {...props}/>; }

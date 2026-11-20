import * as TabsPrimitive from '@radix-ui/react-tabs'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

export const Tabs = TabsPrimitive.Root
export const TabsList = ({ className, ...props }: ComponentProps<typeof TabsPrimitive.List>) => (
  <TabsPrimitive.List className={cn('flex flex-1 gap-1 overflow-x-auto', className)} {...props} />
)
export const TabsTrigger = ({ className, ...props }: ComponentProps<typeof TabsPrimitive.Trigger>) => (
  <TabsPrimitive.Trigger
    className={cn('cursor-pointer whitespace-nowrap rounded-md border border-input bg-card px-3 py-1.5 text-foreground no-underline outline-ring focus-visible:outline-2 focus-visible:outline-offset-2 data-[state=active]:border-primary data-[state=active]:bg-primary data-[state=active]:text-primary-foreground data-[state=active]:underline data-[state=active]:decoration-2 data-[state=active]:underline-offset-4', className)}
    {...props}
  />
)
export const TabsContent = ({ className, ...props }: ComponentProps<typeof TabsPrimitive.Content>) => (
  <TabsPrimitive.Content className={cn('outline-ring focus-visible:outline-2 focus-visible:outline-offset-2', className)} {...props} />
)

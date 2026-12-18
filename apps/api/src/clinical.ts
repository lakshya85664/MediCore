export function clinicalGuard(kind:string,status:string){return kind==='invoice'?status==='completed':kind==='lab_result'?['checked_in','completed'].includes(status):status==='checked_in';}
export function toolName(value:unknown):value is 'appointment_status'|'provider_availability'{return value==='appointment_status'||value==='provider_availability'}
export function boundedText(value:unknown,max=200){return typeof value==='string'&&value.trim().length>0&&value.length<=max}

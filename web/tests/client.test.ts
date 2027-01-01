import { expect, test } from "bun:test";
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { instanceClient, TYPES } from "../src/shared/client";

function fixture(type=TYPES[0], running=false, revision=3) {
  const operations: unknown[]=[];
  const api={
    tauri:{async invoke(command:string){
      if(command==="get_webui_instance") return {instance:{id:"fixture",configRevision:revision},install:{type,instanceIdentity:"identity",spec:{}},reinstallAction:{state:"available"}};
      if(command==="list_instance_launches") return running ? [{instanceId:"fixture",phase:"running"}] : [];
      throw Error("Unexpected invocation");
    }},
    backend:{async fetch(){throw Error("Mutation must never use raw RPC");}},
    instances:{async runOperation(...args:unknown[]){operations.push(args);return {operationId:"operation",message:"copied",result:{copied:1,skipped:0}};}},
  } as unknown as ExtensionApi;
  return {client:instanceClient(api,"fixture",()=>{},async()=>{}),operations};
}

test("configuration import uses the exclusive operation with confirmed identity and revision",async()=>{
  const {client,operations}=fixture();
  expect(await client.call("copy-user-home",{identity:"identity",revision:3})).toEqual({copied:1,skipped:0,notice:"copied"});
  expect(operations).toHaveLength(1);
  expect(operations[0]).toMatchObject(["fixture","copy-user-home",{
    expectedInstanceIdentity:"identity",expectedConfigRevision:3,expectedTypeId:TYPES[0],requestId:expect.any(String),
  }]);
});
test("running, attached and changed instances refuse the confirmed operation",async()=>{
  for(const {client,operations} of [fixture(TYPES[1]),fixture(TYPES[0],true),fixture(TYPES[0],false,4)]) {
    await expect(client.call("copy-user-home",{identity:"identity",revision:3})).rejects.toThrow();
    expect(operations).toHaveLength(0);
  }
  const {client,operations}=fixture();
  await expect(client.call("copy-user-home",{})).rejects.toThrow();
  await expect(client.call("copy-user-home",{identity:"other",revision:3})).rejects.toThrow();
  expect(operations).toHaveLength(0);
});

test("cancel resolves only the in-flight request via authenticated read, then invokes host cancellation", async()=>{
  let requestId: string | null = null;
  let finish!: (value: unknown) => void;
  let started!: () => void;
  const entered = new Promise<void>(resolve => {started=resolve;});
  const operation = new Promise(resolve => {finish=resolve;});
  const cancelled: string[]=[];
  const calls: unknown[]=[];
  const api={
    tauri:{async invoke(command:string){
      if(command==="get_webui_instance") return {instance:{id:"fixture",configRevision:3},install:{type:TYPES[0],instanceIdentity:"identity",spec:{}},reinstallAction:{state:"available"}};
      if(command==="list_instance_launches") return [];
      throw Error("Unexpected invocation");
    }},
    backend:{url:"http://127.0.0.1:12345",async fetch(_path:string,init:RequestInit){
      const body=JSON.parse(String(init.body)); calls.push(body);
      expect(init.headers).toMatchObject({Authorization:"Bearer fixture-token"});
      expect(body).toEqual({method:"active-copy",payload:{instanceId:"fixture",requestId}});
      return Response.json({result:{taskId:"host-task"}});
    }},meta:{host:{bridgeToken:"fixture-token"}},
    instances:{async runOperation(_id:string,_method:string,values:Record<string,string>){requestId=values.requestId;started();return operation;},
      async cancelOperation(id:string){cancelled.push(id);finish({operationId:id,message:"cancelled",result:{}});}},
  } as unknown as ExtensionApi;
  const client=instanceClient(api,"fixture",()=>{},async()=>{});
  expect(await client.cancelCopy()).toBe(false);
  const work=client.call("copy-user-home",{identity:"identity",revision:3});
  await entered;
  expect(await client.cancelCopy()).toBe(true);
  expect(cancelled).toEqual(["host-task"]);
  expect(await work).toEqual({notice:"cancelled"});
  expect(await client.cancelCopy()).toBe(false);
  expect(calls).toHaveLength(1);
});

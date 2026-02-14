access(all) contract MyContract {

 
    access(all) resource interface Module{
    	
    }

    
// model

    access(all) resource UserInfoState {
        init() {}
    }

    access(all) attachment UserInfo_V1 for UserInfoState {
        access(all) var name: String
        access(all) var age: UInt64

        access(contract) init() {
            self.name = ""
            self.age = 0
        }
 

        access(contract) fun initialize(name: String, age: UInt64){
            self.setName(name)
            self.setAge(age)
        }

        access(contract) fun setName(_ value: String) { self.name = value }
        access(contract) fun setAge(_ value: UInt64) { self.age = value }
 
    }


    access(all) attachment UserInfo_V2 for UserInfoState {
        access(all) var name: String
        access(all) var age: UInt64
        access(all) var email: String

        access(contract) init() {
            self.name = ""
            self.age = 0
            self.email = ""
        }
 
        access(contract) fun initialize(name: String, age: UInt64, email:String){
            self.setName(name)
            self.setAge(age)
            self.setEmail(email)
        }

        access(contract) fun migrateFrom(_ prev: &UserInfo_V1) {
           self.initialize(
                name: prev.name, age: prev.age,
                email: "",
            )
        }

        access(contract) fun setName(_ value: String) { self.name = value }
        access(contract) fun setAge(_ value: UInt64) { self.age = value }
        access(contract) fun setEmail(_ value: String) { self.email = value }
    }

    access(all) attachment UserInfo_V3 for UserInfoState {
        access(all) var name: String
        access(all) var age: UInt64
        access(all) var email: String
        access(all) var verified: Bool

        access(contract) init() {
            self.name = ""
            self.age = 0
            self.email = ""
            self.verified = false
        }

        access(contract) fun migrateFrom(_ prev: &UserInfo_V2) {
            self.initialize(
                name: prev.name, age: prev.age, email: prev.email,
                verified: false
            )
        }
 
        access(contract) fun initialize(name: String, age: UInt64, email:String, verified: Bool){
            self.setName(name)
            self.setAge(age)
            self.setEmail(email)
            self.setVerified(verified)
        }

        access(contract) fun setName(_ value: String) { self.name = value }
        access(contract) fun setAge(_ value: UInt64) { self.age = value }
        access(contract) fun setEmail(_ value: String) { self.email = value }
        access(contract) fun setVerified(_ value: Bool) { self.verified = value }
    }

    access(all) attachment UserInfoManager for UserInfoState {
        access(all) var version: UInt64

        access(contract) init(version: UInt64) {
            self.version = version
        }

        access(contract) fun setVersion(_ v: UInt64) {
            self.version = v
        }

        access(contract) fun migrate(_ s: @UserInfoState): @UserInfoState {

            switch(s[UserInfoManager]!.version){
                case 1:
                    let r2 <- attach UserInfo_V2() to <-s
                    let prev = r2[UserInfo_V1]!
                    r2[UserInfo_V2]!.migrateFrom(prev)
                    remove UserInfo_V1 from r2
                    r2[UserInfoManager]!.setVersion(2)
                    return <-self.migrate(<-r2)

                case 2:
                    let r2 <- attach UserInfo_V3() to <-s
                    r2[UserInfo_V3]!.migrateFrom(r2[UserInfo_V2]!)
                    remove UserInfo_V2 from r2
                    r2[UserInfoManager]!.setVersion(3)
                    return <-self.migrate(<-r2)

                default:
                    return <-s

            }
        }
    }
    

// controller 


    access(all) resource UserInfoModule: Module{
        access(all) var userinfo_state: @UserInfoState
       
        access(contract) fun userinfo_createState(name: String, age: UInt64, email: String, verified: Bool): @UserInfoState {
            var state  <- attach UserInfo_V3() to  
                    <- attach UserInfoManager(version: 3) to 
                    <- create UserInfoState()
            state[UserInfo_V3]!.initialize(name: name, age: age, email: email, verified: verified)
            return <-state
        }
 
        access(all) init(name: String, age: UInt64, email:String, verified: Bool){
            self.userinfo_state <- self.userinfo_createState(name: name, age: age, email: email, verified: verified)
        }
        
        access(contract) fun data(): &UserInfo_V3 {
            if let data = self.userinfo_state[UserInfo_V3] {
                return data
            }
            let old <- self.userinfo_state <- create UserInfoState()
            let migrated <- old[UserInfoManager]!.migrate(<-old)
            let placeholder <- self.userinfo_state <- migrated
            destroy placeholder
            return self.userinfo_state[UserInfo_V3]!
        }


        // Typed getters
        access(all) fun name(): String {
            return self.data().name
        }

        access(all) fun age(): UInt64 {
            return self.data().age
        }

        access(all) fun email(): String {
            return self.data().email
        }

        access(all) fun verified(): Bool {
            return self.data().verified
        }

        // Typed setters
        access(contract) fun set_name(_ value: String) {
            self.data().setName(value)
        }

        access(contract) fun set_age(_ value: UInt64) {
            self.data().setAge(value)
        }

        access(contract) fun set_email(_ value: String) {
            self.data().setEmail(value)
        }

        access(contract) fun set_verified(_ value: Bool) {
            self.data().setVerified(value)
        }

    }
    
    access(account) fun createUserInfoModule(name: String, age: UInt64, email:String, verified: Bool): @UserInfoModule{
    	return <- create UserInfoModule(name: name, age: age, email: email, verified: verified)
    }

// view 

    access(all) resource interface UserInfoInterface {
        access(contract) var modules: @{ Type: {Module} }
        
        access(contract) fun userinfo_data(): &UserInfo_V3 {
            var me = ((&self.modules[Type<@UserInfoModule>()] as &{Module}?) as! &UserInfoModule)
            return me.data()
        }
    
        access(contract) fun userinfo(): &UserInfoModule{
            var me = ((&self.modules[Type<@UserInfoModule>()] as &{Module}?) as! &UserInfoModule)
        	return me
        }

    }


// resource that using the pattern



    access(all) resource User: UserInfoInterface {
        access(contract) var modules: @{Type: {Module}}

        init(name: String, age: UInt64, email:String, verified: Bool) {
            self.modules <- {}
            
            //register userinfo module
            var userInfoModule <- MyContract.createUserInfoModule(name: name, age: age, email: email, verified: verified)
            destroy self.modules.insert(key: userInfoModule.getType(), <- userInfoModule)
            
            

        }

        access(all) fun sayHello():String{
        	return "Hello \(self.userinfo().name())"
        }
    }



}
